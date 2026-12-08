"""Phase 3: create -> update -> submit -> cancel -> amend for every poultry document, plus the
approval-workflow version of the same lifecycle. Each test checks the side effects (stock, accounts,
derived numbers) at every step, not just that the call succeeded.

    bench --site <test-site> run-tests --module ob_poultry.tests.test_e2e_lifecycle
"""

import frappe
from frappe.model.workflow import apply_workflow
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, now_datetime, today

from ob_poultry.poultry import setup_defaults

PREFIX = "_T-LC "


def bin_qty(item, warehouse):
	return flt(frappe.db.get_value("Bin", {"item_code": item, "warehouse": warehouse}, "actual_qty"))


def docstatus(doctype, name):
	return frappe.db.get_value(doctype, name, "docstatus")


def amend(doc, **changes):
	new = frappe.copy_doc(doc, ignore_no_copy=False)  # like the Amend button: no-copy fields are cleared
	new.docstatus = 0  # what the Amend button does
	new.amended_from = doc.name
	new.update(changes)
	new.insert()
	return new


class TestLifecycle(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.company = frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value(
			"Company", {}, "name"
		)
		s = frappe.get_single("Poultry Settings")
		s.company = cls.company
		s.save()
		setup_defaults.create_default_masters()
		cls.s = frappe.get_single("Poultry Settings")
		frappe.clear_document_cache("Poultry Settings", "Poultry Settings")
		cls.feed = PREFIX + "Feed"
		if not frappe.db.exists("Item", cls.feed):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": cls.feed,
					"item_group": "All Item Groups",
					"stock_uom": "Kg",
					"is_stock_item": 1,
					"valuation_rate": 80,
				}
			).insert()
		receipt = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"company": cls.company,
				"posting_date": add_days(today(), -90),
				"set_posting_time": 1,
				"items": [
					{
						"item_code": cls.feed,
						"qty": 50000,
						"t_warehouse": cls.s.default_feed_warehouse,
						"basic_rate": 80,
					},
					{
						"item_code": cls.s.day_old_chick_item,
						"qty": 20000,
						"t_warehouse": cls.s.chick_warehouse,
						"basic_rate": 110,
					},
				],
			}
		)
		receipt.insert()
		receipt.submit()
		cls.site = ensure(
			"Poultry Site", PREFIX + "Farm", site_name=PREFIX + "Farm", site_type="Broiler Farm"
		)
		cls.shed = ensure(
			"Poultry Shed",
			PREFIX + "Shed",
			shed_name=PREFIX + "Shed",
			capacity=200000,
			site=cls.site,
			default_feed_warehouse=cls.s.default_feed_warehouse,
		)
		cls.breed = ensure(
			"Poultry Breed", PREFIX + "Broiler", breed_name=PREFIX + "Broiler", breed_type="Broiler"
		)
		cls.breeder = ensure("Poultry Breed", PREFIX + "PS", breed_name=PREFIX + "PS", breed_type="Breeder")
		cls.scheme = ensure(
			"Poultry Growing Charge Scheme",
			PREFIX + "Scheme",
			scheme_name=PREFIX + "Scheme",
			rates=[{"min_weight_g": 0, "rate_per_kg": 250}],
		)
		cls.room = ensure(
			"Poultry Cold Room",
			PREFIX + "Chiller",
			cold_room_name=PREFIX + "Chiller",
			room_type="Chiller",
			min_temp_c=0,
			max_temp_c=4,
		)
		cls.hatchery = ensure(
			"Poultry Hatchery", PREFIX + "Hatchery", hatchery_name=PREFIX + "Hatchery", site=cls.site
		)

	@classmethod
	def tearDownClass(cls):
		for name in frappe.get_all(
			"Workflow", filters={"name": ["like", "Poultry % Approval"]}, pluck="name"
		):
			frappe.delete_doc("Workflow", name, force=1, ignore_permissions=True)
		frappe.clear_cache()
		super().tearDownClass()

	def batch(self, birds=1000, breed_type="Broiler", **kw):
		return frappe.get_doc(
			{
				"doctype": "Poultry Batch",
				"shed": self.shed,
				"breed": self.breed if breed_type == "Broiler" else self.breeder,
				"breed_type": breed_type,
				"start_date": add_days(today(), -40),
				"initial_bird_count": birds,
				**kw,
			}
		).insert()

	def contract(self):
		farmer = frappe.get_doc(
			{"doctype": "Poultry Farmer", "farmer_name": PREFIX + frappe.generate_hash(length=5)}
		).insert()
		return farmer, self.batch(
			farmer=farmer.name, flock_source="Contract", growing_charge_scheme=self.scheme
		)

	# ------------------------------------------------------------------ masters
	def test_master_create_update_delete(self):
		site = frappe.get_doc(
			{"doctype": "Poultry Site", "site_name": PREFIX + "Temp Site", "site_type": "Office"}
		).insert()
		site.location = "Addis Ababa"
		site.save()
		self.assertEqual(frappe.db.get_value("Poultry Site", site.name, "location"), "Addis Ababa")
		room = frappe.get_doc(
			{
				"doctype": "Poultry Cold Room",
				"cold_room_name": PREFIX + "Temp Room",
				"site": site.name,
				"room_type": "Reefer Truck",
				"min_temp_c": 0,
				"max_temp_c": 4,
			}
		).insert()
		self.assertTrue(room.warehouse)
		room.max_temp_c = 5
		room.save()
		self.assertRaises(
			frappe.LinkExistsError, frappe.delete_doc, "Poultry Site", site.name
		)  # still used by the room
		frappe.delete_doc("Poultry Cold Room", room.name)
		frappe.delete_doc("Poultry Site", site.name)
		self.assertFalse(frappe.db.exists("Poultry Site", site.name))
		shed = frappe.get_doc(
			{"doctype": "Poultry Shed", "shed_name": PREFIX + "Temp Shed", "capacity": 500}
		).insert()
		shed.capacity = 800
		shed.save()
		self.assertEqual(shed.available_capacity, 800)
		frappe.delete_doc("Poultry Shed", shed.name)

	# ------------------------------------------------------------------ daily log
	def test_daily_log_lifecycle(self):
		b = self.batch()
		log = frappe.get_doc(
			{
				"doctype": "Poultry Daily Log",
				"batch": b.name,
				"log_date": add_days(today(), -3),
				"mortality_details": [{"cause": "Disease", "count": 4}],
				"feed_item": self.feed,
				"feed_consumed_kg": 50,
				"average_body_weight_g": 1500,
			}
		).insert()
		log.cull_count = 1
		log.save()
		before = bin_qty(self.feed, self.s.default_feed_warehouse)
		log.submit()
		self.assertEqual(before - bin_qty(self.feed, self.s.default_feed_warehouse), 50)
		self.assertEqual(frappe.db.get_value("Poultry Batch", b.name, "current_bird_count"), 995)
		log.cancel()
		self.assertEqual(docstatus("Stock Entry", log.stock_entry), 2)
		self.assertEqual(bin_qty(self.feed, self.s.default_feed_warehouse), before)
		self.assertEqual(frappe.db.get_value("Poultry Batch", b.name, "current_bird_count"), 1000)
		new = amend(log, feed_consumed_kg=60)
		new.submit()
		self.assertEqual(before - bin_qty(self.feed, self.s.default_feed_warehouse), 60)
		self.assertEqual(frappe.db.get_value("Poultry Batch", b.name, "cumulative_feed_kg"), 60)

	# ------------------------------------------------------------------ hatchery
	def test_chick_transfer_lifecycle(self):
		hatch = frappe.get_doc(
			{
				"doctype": "Poultry Hatch",
				"hatchery": self.hatchery,
				"eggs_set": 1200,
				"actual_chicks": 1000,
				"egg_source": "Purchased",
			}
		).insert()
		hatch.status = "Closed"
		hatch.save()
		b = self.batch(birds=1000)
		t = frappe.get_doc(
			{"doctype": "Poultry Chick Transfer", "hatch": hatch.name, "batch": b.name, "quantity": 600}
		).insert()
		t.quantity = 700
		t.save()
		t.submit()
		over = frappe.get_doc(
			{"doctype": "Poultry Chick Transfer", "hatch": hatch.name, "batch": b.name, "quantity": 400}
		)
		self.assertRaises(frappe.ValidationError, over.insert)  # 700 + 400 > 1000
		t.cancel()
		new = amend(t, quantity=1000)  # the cancelled 700 no longer counts
		new.submit()
		self.assertEqual(docstatus("Poultry Chick Transfer", new.name), 1)

	# ------------------------------------------------------------------ eggs
	def test_egg_sale_lifecycle(self):
		b = self.batch(birds=5000, breed_type="Breeder")
		frappe.get_doc(
			{
				"doctype": "Poultry Daily Log",
				"batch": b.name,
				"log_date": add_days(today(), -2),
				"egg_entries": [{"grade": "Table Egg", "production_count": 1000}],
			}
		).insert().submit()
		customer = ensure("Customer", PREFIX + "Bakery", customer_name=PREFIX + "Bakery")
		sale = frappe.get_doc(
			{
				"doctype": "Poultry Egg Sale",
				"batch": b.name,
				"customer": customer,
				"sale_date": today(),
				"items": [{"grade": "Table Egg", "quantity": 600, "rate": 14}],
			}
		).insert()
		sale.items[0].quantity = 700
		sale.save()
		self.assertEqual(sale.total_amount, 9800)
		sale.submit()
		extra = frappe.get_doc(
			{
				"doctype": "Poultry Egg Sale",
				"batch": b.name,
				"customer": customer,
				"sale_date": today(),
				"items": [{"grade": "Table Egg", "quantity": 400, "rate": 14}],
			}
		)
		self.assertRaises(frappe.ValidationError, extra.insert)  # only 300 left
		sale.cancel()
		new = amend(sale)
		new.items[0].quantity = 1000
		new.save()
		new.submit()

	# ------------------------------------------------------------------ processing
	def test_processing_lot_lifecycle(self):
		fresh = next(r.item for r in self.s.product_items if r.product == "Whole Bird - Fresh")
		wh = frappe.db.get_value("Poultry Cold Room", self.room, "warehouse")
		before = bin_qty(fresh, wh)
		lot = frappe.get_doc(
			{
				"doctype": "Poultry Processing Batch",
				"poultry_batch": self.batch().name,
				"birds_received": 900,
				"live_weight_kg": 2100,
				"dressed_weight_kg": 1530,
				"ante_mortem_ok": 1,
				"post_mortem_ok": 1,
				"chiller_temp_c": 3,
				"outputs": [{"product": "Whole Bird - Fresh", "quantity_kg": 1000, "storage": self.room}],
			}
		).insert()
		lot.outputs[0].quantity_kg = 1100
		lot.save()
		self.assertEqual(lot.total_output_kg, 1100)
		lot.submit()
		self.assertEqual(bin_qty(fresh, wh) - before, 1100)
		lot.cancel()
		self.assertEqual(bin_qty(fresh, wh), before)
		new = amend(lot)
		self.assertTrue(new.name.endswith("-1"))
		self.assertEqual(new.lot_number, lot.lot_number + "-1")  # amendment keeps the original lot sequence
		self.assertFalse(new.stock_entry)
		new.submit()
		self.assertEqual(bin_qty(fresh, wh) - before, 1100)

	def test_rendering_and_cold_chain(self):
		r = frappe.get_doc(
			{
				"doctype": "Poultry Rendering Batch",
				"offal_kg": 200,
				"feathers_kg": 100,
				"meat_bone_meal_kg": 50,
			}
		).insert()
		r.feather_meal_kg = 30
		r.save()
		self.assertAlmostEqual(r.recovery_pct, 80 / 300 * 100, places=3)
		r.submit()
		r.cancel()
		amend(r).submit()
		log = frappe.get_doc(
			{
				"doctype": "Poultry Cold Chain Log",
				"cold_room": self.room,
				"reading_time": now_datetime(),
				"temperature_c": 3,
			}
		).insert()
		log.temperature_c = 9
		self.assertRaises(frappe.ValidationError, log.save)  # breach needs a corrective action
		log.reload()
		log.temperature_c = 9
		log.corrective_action = "Door closed, rechecked"
		log.save()
		self.assertEqual(log.status, "Breach")
		frappe.delete_doc("Poultry Cold Chain Log", log.name)

	# ------------------------------------------------------------------ BIOS
	def test_input_issue_lifecycle(self):
		farmer, flock = self.contract()
		issue = frappe.get_doc(
			{
				"doctype": "Poultry Outgrower Input Issue",
				"farmer": farmer.name,
				"poultry_batch": flock.name,
				"input_type": "Day-old Chicks",
				"quantity": 500,
				"uom": "Birds",
			}
		).insert()
		issue.quantity = 600
		issue.save()
		self.assertEqual(issue.amount, 66000)
		before = bin_qty(issue.item, issue.source_warehouse)
		issue.submit()
		self.assertEqual(before - bin_qty(issue.item, issue.source_warehouse), 600)
		issue.cancel()
		self.assertEqual(bin_qty(issue.item, issue.source_warehouse), before)
		amend(issue, quantity=550).submit()
		self.assertEqual(before - bin_qty(issue.item, issue.source_warehouse), 550)

	def test_settlement_lifecycle(self):
		_farmer, flock = self.contract()
		frappe.db.set_value("Poultry Batch", flock.name, {"fcr": 1.8, "total_mortality": 20})
		st = frappe.get_doc(
			{
				"doctype": "Poultry Outgrower Settlement",
				"poultry_batch": flock.name,
				"birds_delivered": 950,
				"avg_weight_kg": 2.2,
			}
		).insert()
		st.avg_weight_kg = 2.4
		st.save()
		self.assertEqual(st.growing_charge, 950 * 2.4 * 250)
		st.submit()
		st.reload()
		je = st.journal_entry
		self.assertEqual((docstatus("Journal Entry", je), st.payment_status), (1, "Unpaid"))
		st.cancel()
		self.assertEqual(docstatus("Journal Entry", je), 2)
		new = amend(st, birds_delivered=960)  # one live settlement per flock: the cancelled one doesn't count
		new.submit()
		new.reload()
		self.assertNotEqual(new.journal_entry, je)
		self.assertEqual(new.payment_status, "Unpaid")

	# ------------------------------------------------------------------ approval workflow lifecycle
	def test_workflow_cancel_and_amend(self):
		setup_defaults.apply_approval_workflows()
		try:
			farmer, flock = self.contract()
			issue = frappe.get_doc(
				{
					"doctype": "Poultry Outgrower Input Issue",
					"farmer": farmer.name,
					"poultry_batch": flock.name,
					"input_type": "Day-old Chicks",
					"quantity": 100,
					"uom": "Birds",
				}
			).insert()
			self.assertEqual(issue.workflow_state, "Draft")
			issue = apply_workflow(issue, "Submit for Approval")
			issue.quantity = 120  # the approver may correct it while pending
			issue.save()
			issue = apply_workflow(issue, "Approve")
			self.assertEqual((issue.workflow_state, issue.docstatus), ("Approved", 1))
			self.assertTrue(issue.stock_entry)
			issue = apply_workflow(issue, "Cancel")
			self.assertEqual((issue.workflow_state, issue.docstatus), ("Cancelled", 2))
			self.assertEqual(docstatus("Stock Entry", issue.stock_entry), 2)
			new = amend(issue)
			self.assertEqual((new.workflow_state, new.docstatus), ("Draft", 0))
			new = apply_workflow(new, "Submit for Approval")
			new = apply_workflow(new, "Approve")
			self.assertEqual(new.docstatus, 1)
		finally:
			setup_defaults.deactivate_approval_workflows()


def ensure(doctype, name, **fields):
	if frappe.db.exists(doctype, name):
		return name
	return frappe.get_doc({"doctype": doctype, **fields}).insert().name
