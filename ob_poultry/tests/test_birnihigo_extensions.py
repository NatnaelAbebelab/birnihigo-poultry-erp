"""Integration tests for the processing / cold-chain / traceability / BIOS / rendering extensions.

Run against a dedicated test site:
    bench --site <test-site> run-tests --module ob_poultry.tests.test_birnihigo_extensions
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, now_datetime, today

PREFIX = "_T-BX "


class TestBirnihigoExtensions(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.site = ensure(
			"Poultry Site", PREFIX + "Plant", site_name=PREFIX + "Plant", site_type="Processing Plant"
		)
		cls.shed = ensure(
			"Poultry Shed", PREFIX + "Shed", shed_name=PREFIX + "Shed", capacity=50000, site=cls.site
		)
		cls.breed = ensure(
			"Poultry Breed", PREFIX + "Broiler", breed_name=PREFIX + "Broiler", breed_type="Broiler"
		)
		cls.breeder_breed = ensure(
			"Poultry Breed", PREFIX + "PS", breed_name=PREFIX + "PS", breed_type="Breeder"
		)
		cls.room = ensure(
			"Poultry Cold Room",
			PREFIX + "Chiller",
			cold_room_name=PREFIX + "Chiller",
			room_type="Chiller",
			min_temp_c=0,
			max_temp_c=4,
		)
		cls.hatchery = ensure("Poultry Hatchery", PREFIX + "Hatchery", hatchery_name=PREFIX + "Hatchery")
		cls.scheme = ensure(
			"Poultry Growing Charge Scheme",
			PREFIX + "Scheme",
			scheme_name=PREFIX + "Scheme",
			rates=[
				{"min_weight_g": 0, "max_weight_g": 1999, "rate_per_kg": 200},
				{"min_weight_g": 2000, "rate_per_kg": 250},
			],
		)
		frappe.db.set_single_value(
			"Poultry Settings", {"bonus_max_fcr": 1.7, "bonus_max_mortality_pct": 5, "bonus_rate_per_kg": 2}
		)

	def make_batch(self, birds=1000, breed_type="Broiler", **kw):
		return frappe.get_doc(
			{
				"doctype": "Poultry Batch",
				"shed": self.shed,
				"breed": self.breed if breed_type == "Broiler" else self.breeder_breed,
				"breed_type": breed_type,
				"start_date": add_days(today(), -40),
				"initial_bird_count": birds,
				**kw,
			}
		).insert()

	def make_lot(self, batch, **kw):
		data = {
			"doctype": "Poultry Processing Batch",
			"processing_date": today(),
			"poultry_batch": batch.name,
			"site": self.site,
			"birds_received": 1000,
			"doa_count": 2,
			"condemned_count": 8,
			"live_weight_kg": 2400,
			"dressed_weight_kg": 1752,
			"halal_slaughter": 1,
			"ante_mortem_ok": 1,
			"post_mortem_ok": 1,
			"chiller_temp_c": 3.0,
			"outputs": [
				{"product": "Whole Bird - Fresh", "quantity_kg": 1500, "storage": self.room},
				{"product": "Offal (to Rendering)", "quantity_kg": 200},
				{"product": "Feathers (to Rendering)", "quantity_kg": 150},
				{"product": "Blood (to Rendering)", "quantity_kg": 80},
			],
		}
		data.update(kw)
		return frappe.get_doc(data).insert()

	# ------------------------------------------------------------------ processing
	def test_processing_yield_and_outputs(self):
		lot = self.make_lot(self.make_batch())
		self.assertEqual(lot.birds_processed, 990)
		self.assertAlmostEqual(lot.dressing_pct, 73.0, places=2)
		self.assertAlmostEqual(lot.avg_live_weight_kg, 2.4, places=3)
		self.assertAlmostEqual(lot.condemned_pct, 0.8, places=2)
		self.assertEqual((lot.offal_kg, lot.feathers_kg, lot.blood_kg), (200, 150, 80))
		self.assertEqual(lot.total_output_kg, 1930)
		self.assertTrue(lot.lot_number.startswith("BRK-"))
		self.assertEqual(lot.haccp_status, "Pass")
		lot.submit()

	def test_processing_rejects_impossible_intake(self):
		batch = self.make_batch(birds=500)
		self.assertRaises(frappe.ValidationError, self.make_lot, batch)  # 1000 received > 500 alive
		batch2 = self.make_batch()
		self.assertRaises(frappe.ValidationError, self.make_lot, batch2, dressed_weight_kg=2500)
		self.assertRaises(frappe.ValidationError, self.make_lot, batch2, doa_count=600, condemned_count=500)

	def test_haccp_hold_blocks_release(self):
		batch = self.make_batch()
		warm = self.make_lot(batch, chiller_temp_c=6.2)
		self.assertEqual(warm.haccp_status, "Fail")
		self.assertRaises(frappe.ValidationError, warm.submit)
		no_inspection = self.make_lot(batch, post_mortem_ok=0)
		self.assertEqual(no_inspection.haccp_status, "Fail")
		no_reading = self.make_lot(batch, chiller_temp_c=None)
		self.assertEqual(no_reading.haccp_status, "Fail")

	# ------------------------------------------------------------------ cold chain
	def test_cold_chain_breach_needs_corrective_action(self):
		ok = frappe.get_doc(
			{
				"doctype": "Poultry Cold Chain Log",
				"cold_room": self.room,
				"reading_time": now_datetime(),
				"temperature_c": 2.5,
			}
		).insert()
		self.assertEqual(ok.status, "OK")
		self.assertEqual(ok.max_temp_c, 4)
		breach = frappe.get_doc(
			{
				"doctype": "Poultry Cold Chain Log",
				"cold_room": self.room,
				"reading_time": now_datetime(),
				"temperature_c": 7,
			}
		)
		self.assertRaises(frappe.ValidationError, breach.insert)
		breach.corrective_action = "Generator started"
		breach.insert()
		self.assertEqual(breach.status, "Breach")

	# ------------------------------------------------------------------ rendering
	def test_rendering_recovery(self):
		r = frappe.get_doc(
			{
				"doctype": "Poultry Rendering Batch",
				"offal_kg": 200,
				"feathers_kg": 150,
				"blood_kg": 50,
				"meat_bone_meal_kg": 60,
				"feather_meal_kg": 45,
				"poultry_oil_kg": 15,
			}
		).insert()
		self.assertEqual(r.total_input_kg, 400)
		self.assertEqual(r.total_output_kg, 120)
		self.assertAlmostEqual(r.recovery_pct, 30.0, places=2)
		bad = frappe.get_doc({"doctype": "Poultry Rendering Batch", "offal_kg": 10, "meat_bone_meal_kg": 20})
		self.assertRaises(frappe.ValidationError, bad.insert)

	# ------------------------------------------------------------------ BIOS
	def make_farmer(self, **kw):
		return frappe.get_doc(
			{"doctype": "Poultry Farmer", "farmer_name": PREFIX + frappe.generate_hash(length=5), **kw}
		).insert()

	def test_youth_flag_from_date_of_birth(self):
		self.assertEqual(self.make_farmer(date_of_birth=add_to_date(today(), years=-24)).is_youth, 1)
		self.assertEqual(self.make_farmer(date_of_birth=add_to_date(today(), years=-31)).is_youth, 0)
		self.assertEqual(self.make_farmer().is_youth, 0)

	def test_settlement_math_with_inputs_and_bonus(self):
		farmer = self.make_farmer(gender="Female")
		batch = self.make_batch(
			flock_source="Contract", farmer=farmer.name, growing_charge_scheme=self.scheme
		)
		frappe.db.set_value(
			"Poultry Batch", batch.name, {"fcr": 1.6, "total_mortality": 40, "current_bird_count": 960}
		)

		def issue(qty, rate, recoverable=1, submit=True):
			doc = frappe.get_doc(
				{
					"doctype": "Poultry Outgrower Input Issue",
					"farmer": farmer.name,
					"poultry_batch": batch.name,
					"input_type": "Feed",
					"quantity": qty,
					"rate": rate,
					"recoverable": recoverable,
				}
			).insert()
			if submit:
				doc.submit()
			return doc

		self.assertEqual(issue(100, 2000).amount, 200000)
		issue(1, 5000, recoverable=0)  # free vet visit: not deducted
		issue(10, 2000, submit=False)  # draft: not deducted

		st = frappe.get_doc(
			{
				"doctype": "Poultry Outgrower Settlement",
				"poultry_batch": batch.name,
				"birds_delivered": 950,
				"avg_weight_kg": 2.2,
			}
		).insert()
		self.assertAlmostEqual(st.total_live_weight_kg, 2090, places=2)
		self.assertEqual(st.rate_per_kg, 250)
		self.assertAlmostEqual(st.growing_charge, 522500, places=2)
		self.assertAlmostEqual(st.mortality_pct, 4.0, places=2)
		self.assertAlmostEqual(st.performance_bonus, 4180, places=2)  # FCR 1.6 <= 1.7 and mortality 4% <= 5%
		self.assertAlmostEqual(st.input_deductions, 200000, places=2)
		self.assertAlmostEqual(st.net_payable, 522500 + 4180 - 200000, places=2)
		st.submit()
		self.assertAlmostEqual(
			frappe.db.get_value("Poultry Batch", batch.name, "growing_charge_amount"), 522500, places=2
		)
		dup = frappe.get_doc(
			{
				"doctype": "Poultry Outgrower Settlement",
				"poultry_batch": batch.name,
				"birds_delivered": 1,
				"avg_weight_kg": 2,
			}
		)
		self.assertRaises(frappe.ValidationError, dup.insert)

	def test_no_bonus_when_fcr_too_high(self):
		farmer = self.make_farmer()
		batch = self.make_batch(
			flock_source="Contract", farmer=farmer.name, growing_charge_scheme=self.scheme
		)
		frappe.db.set_value("Poultry Batch", batch.name, {"fcr": 1.9, "total_mortality": 10})
		st = frappe.get_doc(
			{
				"doctype": "Poultry Outgrower Settlement",
				"poultry_batch": batch.name,
				"birds_delivered": 900,
				"avg_weight_kg": 1.9,
			}
		).insert()
		self.assertEqual(st.rate_per_kg, 200)
		self.assertEqual(st.performance_bonus, 0)

	def test_input_issue_must_match_flock_farmer(self):
		a, b = self.make_farmer(), self.make_farmer()
		batch = self.make_batch(flock_source="Contract", farmer=a.name, growing_charge_scheme=self.scheme)
		doc = frappe.get_doc(
			{
				"doctype": "Poultry Outgrower Input Issue",
				"farmer": b.name,
				"poultry_batch": batch.name,
				"input_type": "Feed",
				"quantity": 1,
				"rate": 1,
			}
		)
		self.assertRaises(frappe.ValidationError, doc.insert)

	# ------------------------------------------------------------------ traceability
	def test_parent_flock_must_be_breeder(self):
		broiler = self.make_batch()
		hatch = frappe.get_doc(
			{
				"doctype": "Poultry Hatch",
				"hatchery": self.hatchery,
				"eggs_set": 1000,
				"egg_source": "Own Parent Stock",
				"parent_flock": broiler.name,
			}
		)
		self.assertRaises(frappe.ValidationError, hatch.insert)
		hatch.egg_source = "Purchased"
		hatch.insert()
		self.assertIsNone(hatch.parent_flock)

	def test_trace_lot_back_to_parent_flock(self):
		from ob_poultry.poultry.report.poultry_traceability.poultry_traceability import execute

		parent = self.make_batch(
			birds=9000, breed_type="Breeder", female_bird_count=8100, male_bird_count=900
		)
		hatch = frappe.get_doc(
			{
				"doctype": "Poultry Hatch",
				"hatchery": self.hatchery,
				"eggs_set": 1300,
				"actual_chicks": 1120,
				"egg_source": "Own Parent Stock",
				"parent_flock": parent.name,
				"hatch_date": add_days(today(), -40),
			}
		).insert()
		broiler = self.make_batch(birds=1100)
		frappe.get_doc(
			{
				"doctype": "Poultry Chick Transfer",
				"hatch": hatch.name,
				"batch": broiler.name,
				"quantity": 1100,
				"transfer_date": add_days(today(), -40),
			}
		).insert().submit()
		frappe.get_doc(
			{
				"doctype": "Poultry Vaccination Record",
				"batch": broiler.name,
				"vaccine_name": "Gumboro",
				"date_given": add_days(today(), -26),
			}
		).insert()
		lot = self.make_lot(broiler)
		lot.submit()
		frappe.get_doc(
			{
				"doctype": "Poultry Cold Chain Log",
				"cold_room": self.room,
				"reading_time": now_datetime(),
				"temperature_c": 9,
				"corrective_action": "Door closed",
			}
		).insert()

		_columns, rows, _msg, _chart, summary = execute({"processing_batch": lot.name})
		refs = {(r["ref_doctype"], r["reference"]) for r in rows}
		self.assertIn(("Poultry Processing Batch", lot.name), refs)
		self.assertIn(("Poultry Batch", broiler.name), refs)
		self.assertIn(("Poultry Hatch", hatch.name), refs)
		self.assertIn(("Poultry Batch", parent.name), refs)
		counts = {s["label"]: s["value"] for s in summary}
		self.assertEqual(counts["Parent Flocks"], 1)
		self.assertGreaterEqual(counts["Vaccinations"], 1)
		self.assertGreaterEqual(counts["Cold Chain Breaches"], 1)

		# Forward trace from the flock finds the lot.
		_columns, rows, *_ = execute({"poultry_batch": broiler.name})
		self.assertIn(
			("Poultry Processing Batch", lot.name), {(r["ref_doctype"], r["reference"]) for r in rows}
		)

	def test_reports_run(self):
		from ob_poultry.poultry.report.bios_outgrower_summary.bios_outgrower_summary import execute as bios
		from ob_poultry.poultry.report.poultry_cold_chain_compliance.poultry_cold_chain_compliance import (
			execute as cold,
		)
		from ob_poultry.poultry.report.poultry_processing_yield.poultry_processing_yield import execute as yld

		for fn in (bios, cold, yld):
			columns, data, *_ = fn({})
			self.assertTrue(columns)
			self.assertIsInstance(data, list)


def ensure(doctype, name, **fields):
	if frappe.db.exists(doctype, name):
		return name
	return frappe.get_doc({"doctype": doctype, **fields}).insert().name
