"""Phase 1: configuration hub, approval workflows and master-data rules.

bench --site <test-site> run-tests --module ob_poultry.tests.test_master_data_and_approvals
"""

import frappe
from frappe.model.workflow import apply_workflow
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, today

from ob_poultry.poultry import setup_defaults

PREFIX = "_T-MD "


class TestMasterDataAndApprovals(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.company = frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value("Company", {}, "name")
		settings = frappe.get_single("Poultry Settings")
		settings.company = cls.company
		settings.set("approval_documents", [])
		settings.set("approval_steps", [])
		settings.save()
		cls.created_first_run = setup_defaults.create_default_masters()
		cls.shed = ensure("Poultry Shed", PREFIX + "Shed", shed_name=PREFIX + "Shed", capacity=10000)
		cls.breed = ensure(
			"Poultry Breed", PREFIX + "Broiler", breed_name=PREFIX + "Broiler", breed_type="Broiler"
		)
		cls.scheme = ensure(
			"Poultry Growing Charge Scheme",
			PREFIX + "Scheme",
			scheme_name=PREFIX + "Scheme",
			rates=[
				{"min_weight_g": 0, "max_weight_g": 1999, "rate_per_kg": 200},
				{"min_weight_g": 2000, "rate_per_kg": 250},
			],
		)

	@classmethod
	def tearDownClass(cls):
		for name in frappe.get_all(
			"Workflow", filters={"name": ["like", "Poultry % Approval"]}, pluck="name"
		):
			frappe.delete_doc("Workflow", name, force=1, ignore_permissions=True)
		frappe.clear_cache()
		super().tearDownClass()

	def batch(self, birds=1000, shed=None, **kw):
		return frappe.get_doc(
			{
				"doctype": "Poultry Batch",
				"shed": shed or self.shed,
				"breed": self.breed,
				"breed_type": "Broiler",
				"start_date": add_days(today(), -40),
				"initial_bird_count": birds,
				**kw,
			}
		).insert()

	# ------------------------------------------------------------------ configuration hub
	def test_default_masters_are_created_once(self):
		s = frappe.get_single("Poultry Settings")
		for field in (
			"company",
			"bios_warehouse",
			"chick_warehouse",
			"default_feed_warehouse",
			"day_old_chick_item",
			"growing_charge_account",
			"input_recovery_account",
			"outgrower_supplier_group",
		):
			self.assertTrue(s.get(field), field)
		self.assertEqual(len(s.product_items), len(setup_defaults.DEFAULT_PRODUCTS))
		self.assertEqual(frappe.db.get_value("Account", s.growing_charge_account, "root_type"), "Expense")
		self.assertTrue(frappe.db.exists("Role", "BIOS Manager"))
		self.assertEqual(len(s.approval_documents), len(setup_defaults.DEFAULT_APPROVALS))
		self.assertEqual(setup_defaults.create_default_masters(), [])  # idempotent

	def test_approval_matrix_validation(self):
		s = frappe.get_single("Poultry Settings")
		s.append(
			"approval_documents",
			{"document_type": "Poultry Egg Sale", "enabled": 1, "preparer_role": "Poultry Manager"},
		)
		self.assertRaises(frappe.ValidationError, s.save)  # enabled with no steps
		s.append(
			"approval_steps",
			{
				"document_type": "Poultry Egg Sale",
				"step": 1,
				"state": "Approved",
				"approver_role": "Poultry Manager",
			},
		)
		self.assertRaises(frappe.ValidationError, s.save)  # reserved state name
		s.approval_steps[-1].state = "Pending Sales Check"
		s.append(
			"approval_steps",
			{
				"document_type": "Poultry Egg Sale",
				"step": 1,
				"state": "Pending X",
				"approver_role": "Poultry Manager",
			},
		)
		self.assertRaises(frappe.ValidationError, s.save)  # duplicate step number
		s.reload()

	def test_workflow_generated_from_matrix(self):
		setup_defaults.apply_approval_workflows()
		wf = frappe.get_doc("Workflow", "Poultry Outgrower Settlement Approval")
		self.assertTrue(wf.is_active)
		states = [s.state for s in wf.states]
		self.assertEqual(
			states,
			[
				"Draft",
				"Pending BIOS Manager Review",
				"Pending Finance Approval",
				"Approved",
				"Rejected",
				"Cancelled",
			],
		)
		approve = [(t.state, t.next_state, t.allowed) for t in wf.transitions if t.action == "Approve"]
		self.assertIn(("Pending Finance Approval", "Approved", "Accounts Manager"), approve)

		# Changing the matrix and re-applying changes the approver.
		s = frappe.get_single("Poultry Settings")
		for row in s.approval_steps:
			if row.document_type == "Poultry Processing Batch":
				row.approver_role = "Poultry Manager"
		s.save()
		setup_defaults.apply_approval_workflows()
		wf = frappe.get_doc("Workflow", "Poultry Processing Batch Approval")
		self.assertIn("Poultry Manager", [t.allowed for t in wf.transitions if t.action == "Approve"])

		# Disabling a document deactivates its workflow.
		s.reload()
		for row in s.approval_documents:
			if row.document_type == "Poultry Outgrower Input Issue":
				row.enabled = 0
		s.save()
		setup_defaults.apply_approval_workflows()
		self.assertFalse(
			frappe.db.get_value("Workflow", "Poultry Outgrower Input Issue Approval", "is_active")
		)
		s.reload()
		setup_defaults.load_default_approval_matrix(s)
		s.save()
		setup_defaults.apply_approval_workflows()

	def test_processing_lot_approval_flow(self):
		setup_defaults.apply_approval_workflows()
		room = ensure(
			"Poultry Cold Room",
			PREFIX + "Chiller",
			cold_room_name=PREFIX + "Chiller",
			room_type="Chiller",
			min_temp_c=0,
			max_temp_c=4,
		)
		lot = frappe.get_doc(
			{
				"doctype": "Poultry Processing Batch",
				"poultry_batch": self.batch().name,
				"birds_received": 900,
				"live_weight_kg": 2100,
				"dressed_weight_kg": 1530,
				"ante_mortem_ok": 1,
				"post_mortem_ok": 1,
				"chiller_temp_c": 6.0,
				"outputs": [{"product": "Whole Bird - Fresh", "quantity_kg": 1500, "storage": room}],
			}
		).insert()
		self.assertEqual(lot.workflow_state, "Draft")
		lot = apply_workflow(lot, "Submit for Approval")
		self.assertEqual(lot.workflow_state, "Pending QA Review")
		self.assertEqual(lot.docstatus, 0)
		self.assertRaises(frappe.ValidationError, apply_workflow, lot, "Approve")  # HACCP gate: chiller 6 °C
		lot.reload()
		lot = apply_workflow(lot, "Reject")
		self.assertEqual(lot.workflow_state, "Rejected")
		lot = apply_workflow(lot, "Revise")
		lot.chiller_temp_c = 3.2
		lot.save()
		lot = apply_workflow(lot, "Submit for Approval")
		lot = apply_workflow(lot, "Approve")
		self.assertEqual((lot.workflow_state, lot.docstatus), ("Approved", 1))

	# ------------------------------------------------------------------ outgrowers
	def test_farmer_becomes_supplier(self):
		f = frappe.get_doc(
			{"doctype": "Poultry Farmer", "farmer_name": PREFIX + "Almaz", "phone": "+251 900 111 222"}
		).insert()
		self.assertTrue(f.supplier)
		self.assertEqual(frappe.db.get_value("Supplier", f.supplier, "supplier_group"), "BIOS Outgrowers")
		f.farmer_name = PREFIX + "Almaz Kebede"
		f.save()
		self.assertEqual(
			frappe.db.get_value("Supplier", f.supplier, "supplier_name"), PREFIX + "Almaz Kebede"
		)
		f.is_active = 0
		f.save()
		self.assertEqual(frappe.db.get_value("Supplier", f.supplier, "disabled"), 1)
		dup = frappe.get_doc(
			{"doctype": "Poultry Farmer", "farmer_name": PREFIX + "Other", "phone": "+251 900 111 222"}
		)
		self.assertRaises(frappe.ValidationError, dup.insert)
		future = frappe.get_doc(
			{
				"doctype": "Poultry Farmer",
				"farmer_name": PREFIX + "Future",
				"date_of_birth": add_to_date(today(), years=1),
			}
		)
		self.assertRaises(frappe.ValidationError, future.insert)

	def test_contract_flock_respects_house_capacity_and_active_flag(self):
		f = frappe.get_doc(
			{"doctype": "Poultry Farmer", "farmer_name": PREFIX + "Small House", "house_capacity": 500}
		).insert()
		self.assertRaises(
			frappe.ValidationError,
			self.batch,
			800,
			flock_source="Contract",
			farmer=f.name,
			growing_charge_scheme=self.scheme,
		)
		self.batch(500, flock_source="Contract", farmer=f.name, growing_charge_scheme=self.scheme)
		f.is_active = 0
		f.save()
		self.assertRaises(
			frappe.ValidationError,
			self.batch,
			100,
			flock_source="Contract",
			farmer=f.name,
			growing_charge_scheme=self.scheme,
		)

	# ------------------------------------------------------------------ facilities
	def test_cold_room_gets_a_warehouse(self):
		room = frappe.get_doc(
			{
				"doctype": "Poultry Cold Room",
				"cold_room_name": PREFIX + "Freezer",
				"room_type": "Frozen Store",
				"min_temp_c": -25,
				"max_temp_c": -18,
			}
		).insert()
		self.assertTrue(room.warehouse)
		self.assertEqual(frappe.db.get_value("Warehouse", room.warehouse, "company"), self.company)
		bad = frappe.get_doc(
			{
				"doctype": "Poultry Cold Room",
				"cold_room_name": PREFIX + "Bad",
				"room_type": "Chiller",
				"min_temp_c": 5,
				"max_temp_c": 0,
			}
		)
		self.assertRaises(frappe.ValidationError, bad.insert)

	def test_shed_occupancy_and_combined_capacity(self):
		shed = frappe.get_doc(
			{
				"doctype": "Poultry Shed",
				"shed_name": PREFIX + frappe.generate_hash(length=5),
				"capacity": 3000,
			}
		).insert()
		self.assertEqual(shed.occupancy_status, "Empty")
		b1 = self.batch(2000, shed=shed.name)
		shed.reload()
		self.assertEqual(
			(shed.occupancy_status, shed.birds_in_shed, shed.available_capacity), ("Occupied", 2000, 1000)
		)
		self.assertRaises(frappe.ValidationError, self.batch, 1500, shed=shed.name)  # 2000 + 1500 > 3000
		b1.close_batch()
		shed.reload()
		self.assertEqual((shed.occupancy_status, shed.birds_in_shed), ("Empty", 0))
		self.batch(1500, shed=shed.name)  # fits once the first flock is closed
		shed.reload()
		shed.is_active = 0
		self.assertRaises(frappe.ValidationError, shed.save)  # can't deactivate an occupied shed
		zero = frappe.get_doc({"doctype": "Poultry Shed", "shed_name": PREFIX + "Zero", "capacity": 0})
		self.assertRaises(frappe.ValidationError, zero.insert)

	def test_growing_charge_brackets(self):
		def scheme(rates):
			return frappe.get_doc(
				{
					"doctype": "Poultry Growing Charge Scheme",
					"scheme_name": PREFIX + frappe.generate_hash(length=6),
					"rates": rates,
				}
			)

		self.assertRaises(
			frappe.ValidationError,
			scheme(
				[
					{"min_weight_g": 0, "max_weight_g": 2000, "rate_per_kg": 1},
					{"min_weight_g": 1900, "rate_per_kg": 1},
				]
			).insert,
		)  # overlap
		self.assertRaises(
			frappe.ValidationError,
			scheme(
				[
					{"min_weight_g": 0, "max_weight_g": 1500, "rate_per_kg": 1},
					{"min_weight_g": 1800, "rate_per_kg": 1},
				]
			).insert,
		)  # gap
		self.assertRaises(
			frappe.ValidationError,
			scheme([{"min_weight_g": 0, "rate_per_kg": 1}, {"min_weight_g": 2000, "rate_per_kg": 1}]).insert,
		)  # open end not last
		self.assertRaises(
			frappe.ValidationError, scheme([{"min_weight_g": 0, "rate_per_kg": 0}]).insert
		)  # zero rate
		ok = scheme(
			[
				{"min_weight_g": 1800, "max_weight_g": 2199, "rate_per_kg": 250},
				{"min_weight_g": 0, "max_weight_g": 1799, "rate_per_kg": 230},
				{"min_weight_g": 2200, "rate_per_kg": 262},
			]
		).insert()
		self.assertEqual(ok.get_rate_for_weight(2350), 262)


def ensure(doctype, name, **fields):
	if frappe.db.exists(doctype, name):
		return name
	return frappe.get_doc({"doctype": doctype, **fields}).insert().name
