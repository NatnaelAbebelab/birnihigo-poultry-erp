"""Phase 2: stock and accounting entries from processing lots, BIOS input issues and settlements.

bench --site <test-site> run-tests --module ob_poultry.tests.test_stock_and_accounts
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, today

from ob_poultry.poultry import accounting, setup_defaults

PREFIX = "_T-SA "


def bin_qty(item, warehouse):
	return flt(frappe.db.get_value("Bin", {"item_code": item, "warehouse": warehouse}, "actual_qty"))


def gl(voucher_no):
	return {
		(r.account, r.party or ""): (flt(r.debit), flt(r.credit))
		for r in frappe.get_all(
			"GL Entry",
			filters={"voucher_no": voucher_no, "is_cancelled": 0},
			fields=["account", "party", "debit", "credit"],
		)
	}


class TestStockAndAccounts(IntegrationTestCase):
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
		# Opening stock: chicks and feed in the default stores.
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": PREFIX + "Feed",
				"item_group": "All Item Groups",
				"stock_uom": "Kg",
				"is_stock_item": 1,
				"valuation_rate": 80,
			}
		).insert() if not frappe.db.exists("Item", PREFIX + "Feed") else None
		se = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"company": cls.company,
				"posting_date": add_days(today(), -60),
				"set_posting_time": 1,
				"items": [
					{
						"item_code": cls.s.day_old_chick_item,
						"qty": 50000,
						"t_warehouse": cls.s.chick_warehouse,
						"basic_rate": 110,
					},
					{
						"item_code": PREFIX + "Feed",
						"qty": 100000,
						"t_warehouse": cls.s.bios_warehouse,
						"basic_rate": 80,
					},
				],
			}
		)
		se.insert()
		se.submit()
		cls.shed = ensure("Poultry Shed", PREFIX + "Shed", shed_name=PREFIX + "Shed", capacity=100000)
		cls.breed = ensure(
			"Poultry Breed", PREFIX + "Broiler", breed_name=PREFIX + "Broiler", breed_type="Broiler"
		)
		cls.scheme = ensure(
			"Poultry Growing Charge Scheme",
			PREFIX + "Scheme",
			scheme_name=PREFIX + "Scheme",
			rates=[{"min_weight_g": 0, "rate_per_kg": 250}],
		)
		cls.chiller = ensure(
			"Poultry Cold Room",
			PREFIX + "Chiller",
			cold_room_name=PREFIX + "Chiller",
			room_type="Chiller",
			min_temp_c=0,
			max_temp_c=4,
		)
		cls.freezer = ensure(
			"Poultry Cold Room",
			PREFIX + "Freezer",
			cold_room_name=PREFIX + "Freezer",
			room_type="Frozen Store",
			min_temp_c=-25,
			max_temp_c=-18,
		)

	def batch(self, birds=1000, **kw):
		return frappe.get_doc(
			{
				"doctype": "Poultry Batch",
				"shed": self.shed,
				"breed": self.breed,
				"breed_type": "Broiler",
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

	# ------------------------------------------------------------------ processing -> stock
	def test_released_lot_receives_meat_into_cold_rooms(self):
		fresh_item = next(r.item for r in self.s.product_items if r.product == "Whole Bird - Fresh")
		breast_item = next(r.item for r in self.s.product_items if r.product == "Breast Fillet")
		chill_wh = frappe.db.get_value("Poultry Cold Room", self.chiller, "warehouse")
		freeze_wh = frappe.db.get_value("Poultry Cold Room", self.freezer, "warehouse")
		before = bin_qty(fresh_item, chill_wh), bin_qty(breast_item, freeze_wh)
		lot = frappe.get_doc(
			{
				"doctype": "Poultry Processing Batch",
				"poultry_batch": self.batch().name,
				"processing_date": add_days(today(), -1),
				"birds_received": 900,
				"live_weight_kg": 2100,
				"dressed_weight_kg": 1530,
				"ante_mortem_ok": 1,
				"post_mortem_ok": 1,
				"chiller_temp_c": 2,
				"outputs": [
					{"product": "Whole Bird - Fresh", "quantity_kg": 800, "storage": self.chiller},
					{"product": "Breast Fillet", "quantity_kg": 200, "storage": self.freezer},
					{"product": "Offal (to Rendering)", "quantity_kg": 170},  # no storage: not stocked
				],
			}
		).insert()
		lot.submit()
		self.assertTrue(lot.stock_entry)
		se = frappe.get_doc("Stock Entry", lot.stock_entry)
		self.assertEqual(
			(se.purpose, str(se.posting_date), len(se.items)),
			("Material Receipt", str(lot.processing_date), 2),
		)
		self.assertEqual(bin_qty(fresh_item, chill_wh) - before[0], 800)
		self.assertEqual(bin_qty(breast_item, freeze_wh) - before[1], 200)
		lot.cancel()
		self.assertEqual(frappe.db.get_value("Stock Entry", lot.stock_entry, "docstatus"), 2)
		self.assertEqual(bin_qty(fresh_item, chill_wh), before[0])

	# ------------------------------------------------------------------ input issue -> stock + recoverable
	def test_chick_issue_moves_stock_and_books_recoverable(self):
		farmer, flock = self.contract()
		issue = frappe.get_doc(
			{
				"doctype": "Poultry Outgrower Input Issue",
				"farmer": farmer.name,
				"poultry_batch": flock.name,
				"input_type": "Day-old Chicks",
				"quantity": 1000,
				"uom": "Birds",
			}
		).insert()
		self.assertEqual(
			(issue.item, issue.source_warehouse), (self.s.day_old_chick_item, self.s.chick_warehouse)
		)
		self.assertEqual(issue.rate, 110)  # from item valuation
		before = bin_qty(issue.item, issue.source_warehouse)
		issue.submit()
		self.assertEqual(before - bin_qty(issue.item, issue.source_warehouse), 1000)
		entries = gl(issue.stock_entry)
		self.assertEqual(entries[(self.s.input_recovery_account, "")][0], 110000)

	def test_feed_bags_convert_to_kg_and_services_post_nothing(self):
		farmer, flock = self.contract()
		feed = frappe.get_doc(
			{
				"doctype": "Poultry Outgrower Input Issue",
				"farmer": farmer.name,
				"poultry_batch": flock.name,
				"input_type": "Feed",
				"item": PREFIX + "Feed",
				"quantity": 4,
				"uom": "Bag (25 kg)",
			}
		).insert()
		self.assertEqual((feed.source_warehouse, feed.rate), (self.s.bios_warehouse, 2000))  # 80/kg x 25
		feed.submit()
		self.assertEqual(frappe.db.get_value("Stock Entry Detail", {"parent": feed.stock_entry}, "qty"), 100)
		visit = frappe.get_doc(
			{
				"doctype": "Poultry Outgrower Input Issue",
				"farmer": farmer.name,
				"poultry_batch": flock.name,
				"input_type": "Technical / Vet Visit",
				"quantity": 1,
				"uom": "Visit",
				"recoverable": 0,
			}
		).insert()
		visit.submit()
		self.assertFalse(visit.stock_entry)

	def test_contract_daily_log_records_feed_without_stock(self):
		_farmer, flock = self.contract()
		log = frappe.get_doc(
			{
				"doctype": "Poultry Daily Log",
				"batch": flock.name,
				"log_date": add_days(today(), -5),
				"feed_item": PREFIX + "Feed",
				"feed_consumed_kg": 120,
			}
		).insert()
		log.submit()
		self.assertFalse(log.stock_entry)  # feed already left stock through the input issue
		self.assertEqual(frappe.db.get_value("Poultry Batch", flock.name, "cumulative_feed_kg"), 120)

	def test_preparer_and_approver_roles_get_access(self):
		email = "_t-officer@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": "Officer", "send_welcome_email": 0}
			).insert()
		user = frappe.get_doc("User", email)
		user.add_roles("Outgrower Officer")
		self.assertTrue(frappe.has_permission("Item", "read", user=email))
		self.assertTrue(frappe.has_permission("Poultry Processing Batch", "read", user=email))
		# Approver roles get read/write/submit on what they approve (the workflow decides *when* they can act).
		user.add_roles("Quality Manager")
		self.assertTrue(frappe.has_permission("Poultry Processing Batch", "submit", user=email))

	# ------------------------------------------------------------------ settlement -> JE -> payment
	def test_settlement_journal_and_payments(self):
		farmer, flock = self.contract()
		frappe.db.set_value("Poultry Batch", flock.name, {"fcr": 1.9, "total_mortality": 30})
		frappe.get_doc(
			{
				"doctype": "Poultry Outgrower Input Issue",
				"farmer": farmer.name,
				"poultry_batch": flock.name,
				"input_type": "Day-old Chicks",
				"quantity": 1000,
				"uom": "Birds",
			}
		).insert().submit()
		st = frappe.get_doc(
			{
				"doctype": "Poultry Outgrower Settlement",
				"poultry_batch": flock.name,
				"settlement_date": today(),
				"birds_delivered": 960,
				"avg_weight_kg": 2.5,
			}
		).insert()
		self.assertEqual((st.growing_charge, st.input_deductions, st.net_payable), (600000, 110000, 490000))
		st.submit()
		st.reload()
		self.assertEqual(st.payment_status, "Unpaid")
		supplier = frappe.db.get_value("Poultry Farmer", farmer.name, "supplier")
		entries = gl(st.journal_entry)
		self.assertEqual(entries[(self.s.growing_charge_account, "")], (600000, 0))
		self.assertEqual(entries[(self.s.input_recovery_account, "")], (0, 110000))
		payable = next(k for k in entries if k[1] == supplier)
		self.assertEqual(entries[payable], (0, 490000))

		# Part payment, then the rest.
		pe = accounting.make_settlement_payment(st.name)
		self.assertEqual(pe.paid_amount, 490000)
		pe.paid_amount = pe.received_amount = pe.references[0].allocated_amount = 200000
		pe.reference_no = "TB-1"
		pe.insert()
		pe.submit()
		st.reload()
		self.assertEqual((st.payment_status, st.paid_amount), ("Partly Paid", 200000))
		pe2 = accounting.make_settlement_payment(st.name)
		self.assertEqual(pe2.paid_amount, 290000)
		pe2.insert()
		pe2.submit()
		st.reload()
		self.assertEqual(st.payment_status, "Paid")
		self.assertRaises(frappe.ValidationError, accounting.make_settlement_payment, st.name)
		self.assertRaises(frappe.ValidationError, st.cancel)  # payments first
		pe2.reload()
		pe2.cancel()
		st.reload()
		self.assertEqual(st.payment_status, "Partly Paid")

	def test_settlement_needs_accounts_configured(self):
		_farmer, flock = self.contract()
		frappe.db.set_value("Poultry Batch", flock.name, {"fcr": 1.9})
		account = self.s.growing_charge_account
		frappe.db.set_single_value("Poultry Settings", "growing_charge_account", None)
		frappe.clear_document_cache("Poultry Settings", "Poultry Settings")
		try:
			st = frappe.get_doc(
				{
					"doctype": "Poultry Outgrower Settlement",
					"poultry_batch": flock.name,
					"birds_delivered": 900,
					"avg_weight_kg": 2,
				}
			).insert()
			self.assertRaises(frappe.ValidationError, st.submit)
		finally:
			frappe.db.set_single_value("Poultry Settings", "growing_charge_account", account)
			frappe.clear_document_cache("Poultry Settings", "Poultry Settings")


def ensure(doctype, name, **fields):
	if frappe.db.exists(doctype, name):
		return name
	return frappe.get_doc({"doctype": doctype, **fields}).insert().name
