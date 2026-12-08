"""Birnihigo Integrated Farms demo data.

    bench --site <site> execute ob_poultry.demo.birnihigo.setup

Idempotent at the top level: if the demo company already has flocks, it stops. Everything is
dated relative to the day it runs, so the demo always looks "current".

All figures (flock sizes, prices, growing-charge rates, outgrower names) are illustrative demo
values, not Birnihigo's real data.
"""

import random
from itertools import pairwise

import frappe
from frappe.utils import add_days, add_to_date, flt, get_datetime, getdate, today

from ob_poultry.poultry.doctype.poultry_shed.poultry_shed import update_occupancy

COMPANY = "Birnihigo Integrated Farms PLC"
ABBR = "BIF"
DEMO_PASSWORD = "Birnihigo@2026"
HOUSE_CAPACITY = 22000
VACCINE_PACK = "BIF-VACPACK"
BROILER_DAYS = 38

rng = random.Random(2026)


def D(offset):
	"""Date `offset` days from today (negative = past)."""
	return add_days(today(), offset)


def log(msg):
	print(f"[birnihigo-demo] {msg}", flush=True)


# --------------------------------------------------------------------------- entry point
def setup():
	frappe.flags.in_demo_seed = True
	complete_setup_wizard()
	if frappe.db.count("Poultry Batch"):
		log("Poultry data already present, skipping seed.")
		return
	branding()
	sites_and_warehouses()
	items_and_stock()
	configure_settings()
	users()
	breeds_benchmarks_vaccines()
	feed_formulas()
	farmers_and_scheme()
	cold_rooms()
	flocks = build_flocks()
	submit_daily_logs(flocks)
	vaccinate(flocks)
	processing_and_closure(flocks)
	outgrower_inputs_and_settlements(flocks)
	cold_chain_logs()
	waste_recovery_logs()
	egg_sales(flocks)
	apply_workflows()
	frappe.db.commit()
	log("Done. Log in as Administrator / admin or manager@birnihigo.demo / " + DEMO_PASSWORD)


# --------------------------------------------------------------------------- setup wizard
def complete_setup_wizard():
	year = getdate(today()).year
	# Ethiopian fiscal year runs Hamle 1 to Sene 30 (8 July to 7 July).
	fy_start = f"{year}-07-08" if getdate(today()) >= getdate(f"{year}-07-08") else f"{year - 1}-07-08"
	fy_end = str(add_days(add_to_date(fy_start, years=1), -1))
	args = frappe._dict(
		{
			"language": "English",
			"country": "Ethiopia",
			"timezone": "Africa/Addis_Ababa",
			"currency": "ETB",
			"full_name": "Farm Manager",
			"email": "manager@birnihigo.demo",
			"password": DEMO_PASSWORD,
			"company_name": COMPANY,
			"company_abbr": ABBR,
			"chart_of_accounts": "Standard",
			"fy_start_date": fy_start,
			"fy_end_date": fy_end,
			"domain": "Manufacturing",
		}
	)
	if not frappe.is_setup_complete():
		from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

		log("Running setup wizard (system settings, timezone, ETB)...")
		result = setup_complete(dict(args))
		if (result or {}).get("status") != "ok":
			raise Exception(f"Setup wizard failed: {result}")
		frappe.db.commit()
	if not frappe.db.exists("Company", COMPANY):
		# ERPNext v16's desk wizard leaves company creation to onboarding; use its programmatic path.
		from erpnext.setup.setup_wizard.setup_wizard import setup_complete as erpnext_setup

		log("Creating company, fiscal year and Ethiopian chart of accounts...")
		erpnext_setup(args)
		frappe.db.commit()
	ensure_fiscal_years(fy_start)
	frappe.db.set_default("company", COMPANY)
	frappe.db.set_single_value("Global Defaults", "default_company", COMPANY)
	frappe.clear_cache()


def ensure_fiscal_years(current_fy_start):
	"""The demo backdates up to ~11 months, so make sure the previous fiscal year exists too."""
	for back in (1,):
		start = add_to_date(current_fy_start, years=-back)
		end = add_days(add_to_date(start, years=1), -1)
		if frappe.db.exists("Fiscal Year", {"year_start_date": start}):
			continue
		frappe.get_doc(
			{
				"doctype": "Fiscal Year",
				"year": f"{getdate(start).year}-{getdate(end).year}",
				"year_start_date": start,
				"year_end_date": end,
			}
		).insert(ignore_permissions=True)


def branding():
	frappe.db.set_single_value("Website Settings", "app_name", "Birnihigo ERP")
	frappe.db.set_single_value("System Settings", "app_name", "Birnihigo ERP")
	frappe.db.set_single_value(
		"Poultry Settings",
		{"eggs_per_tray": 30, "bonus_max_fcr": 1.7, "bonus_max_mortality_pct": 5, "bonus_rate_per_kg": 2},
	)
	# Stock entries are backdated to the log date; allow it without negative-stock surprises.
	frappe.db.set_single_value("Stock Settings", "allow_negative_stock", 0)


def users():
	people = [
		(
			"manager@birnihigo.demo",
			"Farm",
			"Manager",
			[
				"Poultry Manager",
				"System Manager",
				"Stock Manager",
				"Accounts Manager",
				"Quality Manager",
				"BIOS Manager",
				"Processing Supervisor",
				"Outgrower Officer",
			],
		),
		("attendant@birnihigo.demo", "Shed", "Attendant", ["Poultry Attendant"]),
		("qa@birnihigo.demo", "Processing", "Supervisor", ["Processing Supervisor"]),
		("bios@birnihigo.demo", "BIOS", "Field Officer", ["Outgrower Officer"]),
		("qamanager@birnihigo.demo", "QA", "Manager", ["Quality Manager", "Processing Supervisor"]),
		("biosmanager@birnihigo.demo", "BIOS", "Manager", ["BIOS Manager", "Outgrower Officer"]),
		("finance@birnihigo.demo", "Finance", "Manager", ["Accounts Manager", "Accounts User"]),
		("store@birnihigo.demo", "Store", "Keeper", ["Stock Manager", "Stock User"]),
	]
	for email, first, last, roles in people:
		if frappe.db.exists("User", email):
			user = frappe.get_doc("User", email)
		else:
			user = frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": first,
					"last_name": last,
					"send_welcome_email": 0,
				}
			)
			user.insert(ignore_permissions=True)
		user.add_roles(*roles)
		from frappe.utils.password import update_password

		update_password(email, DEMO_PASSWORD)
	for user in ["Administrator"] + [p[0] for p in people]:
		if frappe.get_meta("User").has_field("default_workspace"):
			frappe.db.set_value("User", user, "default_workspace", "Poultry")
	log("Users created")


# --------------------------------------------------------------------------- masters
SITES = [
	("Awash Sebat Breeder Farm", "Breeder Farm", "Awash Sebat, Afar", "High"),
	("Awash Sebat Hatchery", "Hatchery", "Awash Sebat, Afar", "High"),
	("Awash Sebat Broiler Farm", "Broiler Farm", "Awash Sebat, Afar", "High"),
	("Awash Sebat Feed Mill", "Feed Mill", "Awash Sebat, Afar", "Medium"),
	("Awash Sebat Processing Plant", "Processing Plant", "Awash Sebat, Afar", "High"),
	("Awash Sebat Rendering Plant", "Rendering Plant", "Awash Sebat, Afar", "Medium"),
	("BIOS Cluster - Awash Fentale", "Outgrower Cluster", "Awash Fentale, Afar", "Medium"),
	("BIOS Cluster - Amibara", "Outgrower Cluster", "Amibara, Afar", "Medium"),
	("Addis Ababa Liaison Office", "Office", "Addis Ababa", None),
]


def sites_and_warehouses():
	for name, stype, loc, bio in SITES:
		frappe.get_doc(
			{
				"doctype": "Poultry Site",
				"site_name": name,
				"site_type": stype,
				"location": loc,
				"region": "Afar" if "Afar" in loc else "Addis Ababa",
				"biosecurity_level": bio,
			}
		).insert()
	parent = (
		frappe.db.get_value(
			"Warehouse", {"company": COMPANY, "is_group": 1, "parent_warehouse": ["in", ["", None]]}
		)
		or f"All Warehouses - {ABBR}"
	)
	for wh in (
		"Feed Store - Breeder Farm",
		"Feed Store - Broiler Farm",
		"BIOS Outgrower Feed",
		"Feed Mill Raw Materials",
		"Feed Mill Finished Goods",
	):
		if not frappe.db.exists("Warehouse", f"{wh} - {ABBR}"):
			frappe.get_doc(
				{"doctype": "Warehouse", "warehouse_name": wh, "company": COMPANY, "parent_warehouse": parent}
			).insert()

	def shed(name, site, cap, wh):
		frappe.get_doc(
			{
				"doctype": "Poultry Shed",
				"shed_name": name,
				"capacity": cap,
				"site": site,
				"location": site,
				"is_active": 1,
				"default_feed_warehouse": f"{wh} - {ABBR}",
			}
		).insert()

	for h in ("A", "B"):
		shed(f"Breeder House {h}", "Awash Sebat Breeder Farm", 10000, "Feed Store - Breeder Farm")
	for h in range(1, 6):
		shed(f"Broiler House {h}", "Awash Sebat Broiler Farm", HOUSE_CAPACITY, "Feed Store - Broiler Farm")
	frappe.get_doc(
		{
			"doctype": "Poultry Hatchery",
			"hatchery_name": "Birnihigo Hatchery",
			"location": "Awash Sebat",
			"site": "Awash Sebat Hatchery",
			"capacity_eggs": 115000,
			"is_active": 1,
		}
	).insert()
	log("Sites, sheds, warehouses created")


FEEDS = {
	# code: (name, ETB per 25 kg bag)
	"BIF-PRESTARTER": ("Birnihigo Broiler Pre-Starter", 2250),
	"BIF-STARTER": ("Birnihigo Broiler Starter", 2150),
	"BIF-FINISHER": ("Birnihigo Broiler Finisher", 2050),
	"BIF-BREEDER": ("Birnihigo Breeder Layer Feed", 1950),
}
RAW = {
	"RM-MAIZE": ("Maize (Yellow)", 42),
	"RM-SBM": ("Soybean Meal", 95),
	"RM-WBRAN": ("Wheat Bran", 28),
	"RM-MORINGA": ("Moringa Leaf Meal (Afar)", 60),
	"RM-LIME": ("Limestone", 9),
	"RM-DCP": ("Dicalcium Phosphate", 120),
	"RM-SALT": ("Salt", 12),
	"RM-PREMIX": ("Vitamin-Mineral Premix", 380),
	"RM-COCCI": ("Coccidiostat", 950),
}


def items_and_stock():
	if not frappe.db.exists("UOM", "Bag"):
		frappe.get_doc({"doctype": "UOM", "uom_name": "Bag"}).insert()
	for group in ("Poultry Feed", "Feed Raw Materials", "Poultry Products"):
		if not frappe.db.exists("Item Group", group):
			frappe.get_doc(
				{"doctype": "Item Group", "item_group_name": group, "parent_item_group": "All Item Groups"}
			).insert()

	def item(code, name, group, rate, bag=False):
		doc = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_name": name,
				"item_group": group,
				"stock_uom": "Kg",
				"is_stock_item": 1,
				"valuation_rate": rate,
				"standard_rate": rate,
				"uoms": [{"uom": "Bag", "conversion_factor": 25}] if bag else [],
				"item_defaults": [
					{"company": COMPANY, "default_warehouse": f"Feed Mill Finished Goods - {ABBR}"}
				],
			}
		)
		doc.insert()

	for code, (name, bag_price) in FEEDS.items():
		item(code, name, "Poultry Feed", bag_price / 25, bag=True)
	for code, (name, rate) in RAW.items():
		item(code, name, "Feed Raw Materials", rate)

	receipts = {
		"Feed Store - Broiler Farm": {"BIF-PRESTARTER": 90000, "BIF-STARTER": 220000, "BIF-FINISHER": 380000},
		"BIOS Outgrower Feed": {"BIF-PRESTARTER": 12000, "BIF-STARTER": 30000, "BIF-FINISHER": 50000},
		"Feed Store - Breeder Farm": {"BIF-BREEDER": 120000},
		"Feed Mill Raw Materials": {k: 50000 for k in RAW},
	}
	se = frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"company": COMPANY,
			"posting_date": D(-330),
			"set_posting_time": 1,
			"items": [],
		}
	)
	for wh, items in receipts.items():
		for code, qty in items.items():
			rate = FEEDS[code][1] / 25 if code in FEEDS else RAW[code][1]
			se.append(
				"items", {"item_code": code, "qty": qty, "t_warehouse": f"{wh} - {ABBR}", "basic_rate": rate}
			)
	se.insert()
	se.submit()
	log("Feed items and opening stock created")


COBB_WEIGHT = {0: 42, 7: 190, 14: 480, 21: 950, 28: 1550, 35: 2200, 42: 2800}
COBB_FEED = {0: 14, 7: 32, 14: 75, 21: 120, 28: 160, 35: 195, 42: 215}  # g/bird/day


def interp(table, day):
	keys = sorted(table)
	for a, b in pairwise(keys):
		if a <= day <= b:
			return table[a] + (table[b] - table[a]) * (day - a) / (b - a)
	return table[keys[-1]]


def configure_settings():
	"""Point Poultry Settings at the demo's warehouses, then let it create the remaining defaults."""
	from ob_poultry.poultry import setup_defaults

	settings = frappe.get_single("Poultry Settings")
	settings.company = COMPANY
	settings.default_feed_warehouse = f"Feed Store - Broiler Farm - {ABBR}"
	settings.bios_warehouse = f"BIOS Outgrower Feed - {ABBR}"
	created = setup_defaults.create_default_masters(settings)
	settings.reload()
	# Opening chick and vaccine stock, so live input issues to outgrowers have something to draw from.
	if not frappe.db.exists("Item", VACCINE_PACK):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": VACCINE_PACK,
				"item_name": "Broiler Vaccine & Vitamin Pack (per bird)",
				"item_group": "Poultry Products",
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"valuation_rate": 6,
			}
		).insert()
	se = frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"company": COMPANY,
			"posting_date": D(-330),
			"set_posting_time": 1,
			"remarks": "Opening chick and vaccine stock",
			"items": [
				{
					"item_code": settings.day_old_chick_item,
					"qty": 30000,
					"t_warehouse": settings.chick_warehouse,
					"basic_rate": 110,
				},
				{
					"item_code": VACCINE_PACK,
					"qty": 100000,
					"t_warehouse": settings.bios_warehouse,
					"basic_rate": 6,
				},
			],
		}
	)
	se.insert()
	se.submit()
	log(f"Poultry Settings configured ({len(created)} default masters created)")


def apply_workflows():
	"""Approval workflows go live last, so the historical demo records above are already approved."""
	from ob_poultry.poultry import setup_defaults

	for line in setup_defaults.apply_approval_workflows():
		log(f"Workflow: {line}")


def breeds_benchmarks_vaccines():
	frappe.get_doc(
		{
			"doctype": "Poultry Breed",
			"breed_name": "Cobb 500",
			"breed_type": "Broiler",
			"standard_fcr": 1.6,
			"description": "Cobb 500 broiler: fast growth, efficient FCR.",
		}
	).insert()
	frappe.get_doc(
		{
			"doctype": "Poultry Breed",
			"breed_name": "Cobb 500 Parent Stock",
			"breed_type": "Breeder",
			"standard_fcr": 0,
			"description": "Cobb 500 parent stock producing hatching eggs.",
		}
	).insert()
	cum_feed = 0
	for day in range(0, 43, 7):
		cum_feed += sum(interp(COBB_FEED, d) for d in range(max(day - 6, 0), day + 1)) if day else 0
		weight = COBB_WEIGHT[day]
		frappe.get_doc(
			{
				"doctype": "Poultry Benchmark",
				"breed": "Cobb 500",
				"age_in_days": day,
				"standard_mortality_pct": 0.3 if day <= 7 else 0.1,
				"standard_feed_per_bird_g": interp(COBB_FEED, day),
				"standard_body_weight_g": weight,
				"standard_fcr": round(cum_feed / weight, 3) if day else 0,
			}
		).insert()
	frappe.get_doc(
		{
			"doctype": "Poultry Vaccination Schedule Template",
			"template_name": "Cobb 500 Broiler - Afar Programme",
			"breed": "Cobb 500",
			"is_active": 1,
			"items": [
				{
					"age_in_days": 0,
					"vaccine_name": "Marek's Disease (HVT)",
					"dose": "0.2 ml",
					"method": "SubCutaneous",
				},
				{
					"age_in_days": 7,
					"vaccine_name": "Newcastle + IB (Hitchner B1)",
					"dose": "1 drop",
					"method": "Eye Drop",
				},
				{
					"age_in_days": 14,
					"vaccine_name": "Gumboro (IBD Intermediate)",
					"dose": "1 dose",
					"method": "Drinking Water",
				},
				{
					"age_in_days": 21,
					"vaccine_name": "Newcastle (LaSota) Booster",
					"dose": "1 dose",
					"method": "Drinking Water",
				},
				{
					"age_in_days": 24,
					"vaccine_name": "Gumboro Booster",
					"dose": "1 dose",
					"method": "Drinking Water",
				},
			],
		}
	).insert()
	log("Breeds, Cobb 500 benchmarks and vaccination programme created")


def feed_formulas():
	formulas = {
		"Broiler Starter 22% CP": (
			"BIF-STARTER",
			{
				"RM-MAIZE": 560,
				"RM-SBM": 330,
				"RM-MORINGA": 30,
				"RM-WBRAN": 20,
				"RM-LIME": 15,
				"RM-DCP": 18,
				"RM-SALT": 3,
				"RM-PREMIX": 2.5,
				"RM-COCCI": 0.5,
			},
			[("Crude Protein", 22, "%"), ("ME", 3000, "kcal/kg"), ("Calcium", 0.95, "%")],
		),
		"Broiler Finisher 19% CP": (
			"BIF-FINISHER",
			{
				"RM-MAIZE": 640,
				"RM-SBM": 260,
				"RM-MORINGA": 25,
				"RM-WBRAN": 30,
				"RM-LIME": 14,
				"RM-DCP": 15,
				"RM-SALT": 3,
				"RM-PREMIX": 2.5,
				"RM-COCCI": 0.5,
			},
			[("Crude Protein", 19, "%"), ("ME", 3150, "kcal/kg"), ("Calcium", 0.85, "%")],
		),
		"Breeder Layer 16% CP": (
			"BIF-BREEDER",
			{
				"RM-MAIZE": 600,
				"RM-SBM": 200,
				"RM-WBRAN": 90,
				"RM-MORINGA": 20,
				"RM-LIME": 70,
				"RM-DCP": 15,
				"RM-SALT": 3,
				"RM-PREMIX": 2,
			},
			[("Crude Protein", 16, "%"), ("ME", 2800, "kcal/kg"), ("Calcium", 3.4, "%")],
		),
	}
	for name, (feed_item, ingredients, nutrients) in formulas.items():
		doc = frappe.get_doc(
			{
				"doctype": "Poultry Feed Formula",
				"feed_name": name,
				"feed_item": feed_item,
				"batch_size_kg": 1000,
				"is_active": 1,
				"ingredients": [
					{
						"raw_material": k,
						"quantity_kg": v,
						"category": "Medicine" if k == "RM-COCCI" else "Raw Material",
					}
					for k, v in ingredients.items()
				],
				"nutrients": [{"nutrient": n, "value": v, "unit": u} for n, v, u in nutrients],
			}
		).insert()
		try:
			doc.create_or_update_bom()
		except Exception as e:  # keep the demo going even if BOM settings differ
			log(f"BOM for {name} skipped: {e}")
	try:
		for formula, batches, actual in (
			("Broiler Starter 22% CP", 6, 5940),
			("Broiler Finisher 19% CP", 10, 9870),
		):
			frappe.get_doc(
				{
					"doctype": "Poultry Feed Production",
					"formula": formula,
					"planned_batches": batches,
					"actual_output_kg": actual,
				}
			).insert()
	except Exception as e:
		log(f"Feed production records skipped: {e}")
	log("Feed formulas (with moringa) and BOMs created")


FARMERS = [
	# name, gender, age, cluster, cohort, house capacity, woreda
	("Fatuma Ali", "Female", 24, "BIOS Cluster - Awash Fentale", "BIOS 2026 Cohort A", 1200, "Awash Fentale"),
	(
		"Hawa Mohammed",
		"Female",
		31,
		"BIOS Cluster - Awash Fentale",
		"BIOS 2026 Cohort A",
		1000,
		"Awash Fentale",
	),
	("Ahmed Ibrahim", "Male", 27, "BIOS Cluster - Amibara", "BIOS 2026 Cohort A", 1500, "Amibara"),
	("Amina Hassen", "Female", 22, "BIOS Cluster - Amibara", "BIOS 2026 Cohort B", 1000, "Amibara"),
	("Zahra Abdu", "Female", 26, "BIOS Cluster - Awash Fentale", "BIOS 2026 Cohort B", 1000, "Awash Fentale"),
	("Mohammed Yassin", "Male", 45, "BIOS Cluster - Amibara", "BIOS 2026 Cohort B", 2000, "Amibara"),
	("Kedir Omar", "Male", 35, "BIOS Cluster - Awash Fentale", "BIOS 2026 Cohort C", 1500, "Awash Fentale"),
	("Meron Tesfaye", "Female", 28, "BIOS Cluster - Amibara", "BIOS 2026 Cohort C", 1200, "Amibara"),
	("Seid Hamid", "Male", 23, "BIOS Cluster - Amibara", "BIOS 2026 Cohort C", 1000, "Amibara"),
	(
		"Halima Usman",
		"Female",
		33,
		"BIOS Cluster - Awash Fentale",
		"BIOS 2026 Cohort C",
		800,
		"Awash Fentale",
	),
]


def farmers_and_scheme():
	frappe.get_doc(
		{
			"doctype": "Poultry Growing Charge Scheme",
			"scheme_name": "BIOS Buy-back 2026",
			"is_active": 1,
			"description": "Live-weight buy-back price paid to BIOS outgrowers by average bird weight. Chicks, feed and vaccines are issued on credit and recovered at settlement.",
			"rates": [
				{"min_weight_g": 0, "max_weight_g": 1799, "rate_per_kg": 230},
				{"min_weight_g": 1800, "max_weight_g": 2199, "rate_per_kg": 250},
				{"min_weight_g": 2200, "max_weight_g": 2599, "rate_per_kg": 262},
				{"min_weight_g": 2600, "rate_per_kg": 255},
			],
		}
	).insert()
	frappe.local.demo_farmers = {}
	for i, (name, gender, age, cluster, cohort, cap, woreda) in enumerate(FARMERS):
		dob = add_days(add_to_date(today(), years=-age), -rng.randint(10, 300))
		f = frappe.get_doc(
			{
				"doctype": "Poultry Farmer",
				"farmer_name": name,
				"phone": f"+251 9{11 + i:02d} 000 {100 + i}",
				"branch": cluster.replace("BIOS Cluster - ", ""),
				"line": cohort,
				"is_active": 1,
				"program": "BIOS",
				"cohort": cohort,
				"enrollment_date": D(-200 + i * 10),
				"field_officer": "Yonas Bekele" if "Amibara" in cluster else "Selam Girma",
				"gender": gender,
				"date_of_birth": dob,
				"site": cluster,
				"woreda": woreda,
				"kebele": f"Kebele {i % 4 + 1:02d}",
				"house_capacity": cap,
				"address": f"{woreda}, Afar",
			}
		).insert()
		frappe.local.demo_farmers[name] = f.name
		frappe.get_doc(
			{
				"doctype": "Poultry Shed",
				"shed_name": f"BIOS House - {name}",
				"capacity": cap,
				"site": cluster,
				"location": woreda,
				"is_active": 1,
				"default_feed_warehouse": f"BIOS Outgrower Feed - {ABBR}",
			}
		).insert()
	log(f"{len(FARMERS)} BIOS outgrowers created")


COLD_ROOMS = [
	("Chiller 1 (Fresh)", "Chiller", 0, 4, 12000),
	("Blast Freezer", "Blast Freezer", -40, -28, 6000),
	("Frozen Store A", "Frozen Store", -25, -18, 60000),
	("Reefer Truck 01", "Reefer Truck", 0, 4, 5000),
]


def cold_rooms():
	for name, rtype, lo, hi, cap in COLD_ROOMS:
		frappe.get_doc(
			{
				"doctype": "Poultry Cold Room",
				"cold_room_name": name,
				"site": "Awash Sebat Processing Plant",
				"room_type": rtype,
				"min_temp_c": lo,
				"max_temp_c": hi,
				"capacity_kg": cap,
				"is_active": 1,
			}
		).insert()


# --------------------------------------------------------------------------- flocks & hatches
def build_flocks():
	"""Create breeder flocks, hatches, chick transfers and broiler flocks. Returns flock plan dicts."""
	breeders = {}
	for key, shed, start, hens, cocks in (
		("PF1", "Breeder House A", -300, 8200, 900),
		("PF2", "Breeder House B", -220, 8600, 950),
	):
		b = frappe.get_doc(
			{
				"doctype": "Poultry Batch",
				"shed": shed,
				"breed": "Cobb 500 Parent Stock",
				"breed_type": "Breeder",
				"start_date": D(start),
				"status": "Active",
				"initial_bird_count": hens + cocks,
				"female_bird_count": hens,
				"male_bird_count": cocks,
				"flock_source": "Owned",
				"source": "Imported Cobb 500 parent stock (day-old)",
			}
		).insert()
		breeders[key] = b.name

	# placement offset (days ago), hatch parent, company house, outgrowers placed from the same hatch
	plan = [
		(-95, "PF1", "Broiler House 1", ["Fatuma Ali"]),
		(-70, "PF2", "Broiler House 2", ["Hawa Mohammed", "Ahmed Ibrahim"]),
		(-45, "PF1", "Broiler House 3", ["Amina Hassen", "Zahra Abdu"]),
		(-30, "PF2", "Broiler House 4", ["Mohammed Yassin"]),
		(-16, "PF1", "Broiler House 5", ["Kedir Omar", "Meron Tesfaye"]),
	]
	flocks = [
		{"key": k, "name": v, "type": "breeder", "start": D(-300 if k == "PF1" else -220)}
		for k, v in breeders.items()
	]
	for placed, parent, house, growers in plan:
		company_birds = 20000
		grower_birds = {g: next(f[5] for f in FARMERS if f[0] == g) for g in growers}
		chicks_needed = company_birds + sum(grower_birds.values())
		eggs_set = int(chicks_needed / 0.86) + rng.randint(200, 600)
		actual = int(eggs_set * rng.uniform(0.855, 0.885))
		hatch = frappe.get_doc(
			{
				"doctype": "Poultry Hatch",
				"hatchery": "Birnihigo Hatchery",
				"egg_source": "Own Parent Stock",
				"parent_flock": breeders[parent],
				"status": "Closed",
				"schedule_date": D(placed - 23),
				"setting_date": D(placed - 21),
				"candling_date": D(placed - 11),
				"transfer_date": D(placed - 3),
				"hatch_date": D(placed),
				"eggs_set": eggs_set,
				"standard_hatchability_pct": 86,
				"actual_chicks": actual,
				"notes": "Cobb 500 hatching eggs from own parent stock",
			}
		).insert()
		targets = [(house, company_birds, "Owned", None)] + [
			(f"BIOS House - {g}", n, "Contract", g) for g, n in grower_birds.items()
		]
		for shed, birds, source, grower in targets:
			doc = {
				"doctype": "Poultry Batch",
				"shed": shed,
				"breed": "Cobb 500",
				"breed_type": "Broiler",
				"start_date": D(placed),
				"status": "Active",
				"initial_bird_count": birds,
				"flock_source": source,
				"source": f"Birnihigo Hatchery, {hatch.name}",
			}
			if grower:
				doc.update(
					{
						"farmer": frappe.local.demo_farmers[grower],
						"growing_charge_scheme": "BIOS Buy-back 2026",
					}
				)
			batch = frappe.get_doc(doc).insert()
			ct = frappe.get_doc(
				{
					"doctype": "Poultry Chick Transfer",
					"hatch": hatch.name,
					"batch": batch.name,
					"transfer_date": D(placed),
					"quantity": birds,
				}
			).insert()
			ct.submit()
			flocks.append(
				{
					"name": batch.name,
					"type": "broiler",
					"start": D(placed),
					"placed": placed,
					"grower": grower,
					"closes": placed + BROILER_DAYS <= -1,
					"hatch": hatch.name,
				}
			)

	# Hatches still in progress (for the hatchery screen)
	frappe.get_doc(
		{
			"doctype": "Poultry Hatch",
			"hatchery": "Birnihigo Hatchery",
			"egg_source": "Own Parent Stock",
			"parent_flock": breeders["PF2"],
			"status": "Setting",
			"schedule_date": D(-12),
			"setting_date": D(-10),
			"candling_date": D(0),
			"eggs_set": 27500,
			"standard_hatchability_pct": 86,
		}
	).insert()
	frappe.get_doc(
		{
			"doctype": "Poultry Hatch",
			"hatchery": "Birnihigo Hatchery",
			"egg_source": "Own Parent Stock",
			"parent_flock": breeders["PF1"],
			"status": "Scheduled",
			"schedule_date": D(3),
			"eggs_set": 28000,
			"standard_hatchability_pct": 86,
		}
	).insert()
	log(f"{len(flocks)} flocks and 7 hatches created")
	return flocks


# --------------------------------------------------------------------------- daily logs
def feed_item_for(age):
	return "BIF-PRESTARTER" if age <= 10 else ("BIF-STARTER" if age <= 24 else "BIF-FINISHER")


def broiler_logs(flock, initial):
	start = getdate(flock["start"])
	last_day = BROILER_DAYS if flock["closes"] else (getdate(today()) - start).days
	alive = initial
	contract = flock["grower"] is not None
	perf = rng.uniform(0.99, 1.05) if not contract else rng.uniform(0.96, 1.05)
	logs = []
	for age in range(1, last_day + 1):
		date = add_days(start, age)
		base = 0.0022 if age <= 7 else 0.0006
		heat = rng.random() < 0.08
		rate = base * (2.4 if heat else 1) * (1.1 if contract else 1) * rng.uniform(0.5, 1.5)
		dead = max(0, round(alive * rate))
		causes = []
		if dead:
			if heat:
				causes.append(("Heat Stress", max(1, round(dead * 0.6))))
			if age <= 7:
				causes.append(("Unknown", dead - sum(c for _, c in causes)))
			else:
				rest = dead - sum(c for _, c in causes)
				d = round(rest * 0.4)
				causes += [("Disease", d), ("Injury", rest - d)]
			causes = [(c, n) for c, n in causes if n > 0]
		cull = rng.choice([0, 0, 0, 1, 2, 3]) if age > 10 else 0
		alive_after = alive - dead - cull
		feed_g = interp(COBB_FEED, age) * 0.93 * rng.uniform(0.96, 1.04) / perf
		feed_kg = round(alive * feed_g / 1000, 1)
		weight = round(interp(COBB_WEIGHT, age) * perf * rng.uniform(0.98, 1.02))
		logs.append(
			{
				"doctype": "Poultry Daily Log",
				"batch": flock["name"],
				"log_date": date,
				"average_body_weight_g": weight,
				"cull_count": cull,
				"mortality_details": [{"cause": c, "count": n, "sex": "Unspecified"} for c, n in causes],
				"feed_item": feed_item_for(age),
				"feed_consumed_kg": feed_kg,
				"water_consumed_liters": round(feed_kg * rng.uniform(1.8, 2.3) * (1.25 if heat else 1), 1),
				"notes": "Afternoon heat: extra misting and water lines flushed" if heat else "",
			}
		)
		alive = alive_after
	return logs


def breeder_logs(flock, initial):
	logs = []
	alive = initial
	for back in range(27, -1, -1):  # last 28 days including today
		date = D(-back)
		dead = rng.choice([0, 1, 1, 2, 3])
		hens_equiv = alive * 0.9
		eggs = int(hens_equiv * rng.uniform(0.74, 0.82))
		hatching = int(eggs * rng.uniform(0.90, 0.93))
		cracked = int(eggs * 0.012)
		dy = int(eggs * 0.006)
		table = eggs - hatching - cracked - dy
		logs.append(
			{
				"doctype": "Poultry Daily Log",
				"batch": flock["name"],
				"log_date": date,
				"cull_count": 0,
				"mortality_details": [{"cause": "Unknown", "count": dead, "sex": "Female"}] if dead else [],
				"feed_item": "BIF-BREEDER",
				"feed_qty": round(alive * 0.165 / 25),
				"feed_uom": "Bag",
				"water_consumed_liters": round(alive * 0.33),
				"egg_entries": [
					{"grade": "Hatching Egg", "production_count": hatching, "avg_weight_g": 62},
					{"grade": "Table Egg", "production_count": table, "avg_weight_g": 58},
					{"grade": "Cracked Egg", "production_count": cracked},
					{"grade": "Double Yolk", "production_count": dy},
				],
			}
		)
		alive -= dead
	return logs


def submit_daily_logs(flocks):
	all_logs = []
	for f in flocks:
		initial = frappe.db.get_value("Poultry Batch", f["name"], "initial_bird_count")
		all_logs += broiler_logs(f, initial) if f["type"] == "broiler" else breeder_logs(f, initial)
	all_logs.sort(key=lambda d: str(d["log_date"]))
	log(f"Submitting {len(all_logs)} daily logs (each posts a feed Stock Entry)...")
	for i, data in enumerate(all_logs, 1):
		doc = frappe.get_doc(data)
		doc.insert()
		doc.submit()
		if i % 100 == 0:
			frappe.db.commit()
			log(f"  {i}/{len(all_logs)}")
	frappe.db.commit()


def vaccinate(flocks):
	for f in flocks:
		if f["type"] != "broiler":
			continue
		for due in frappe.get_all(
			"Poultry Vaccination Due",
			filters={"batch": f["name"], "due_date": ["<=", today()]},
			fields=["name", "vaccine_name", "dose", "due_date", "age_in_days"],
		):
			frappe.get_doc(
				{
					"doctype": "Poultry Vaccination Record",
					"batch": f["name"],
					"due": due.name,
					"vaccine_name": due.vaccine_name,
					"dose": due.dose,
					"date_given": due.due_date,
					"administered_by": "Hatchery team"
					if due.age_in_days == 0
					else ("BIOS field vet" if f["grower"] else "Dr. Hanna Tadesse"),
				}
			).insert()
	log("Vaccination records created")


# --------------------------------------------------------------------------- processing
def processing_and_closure(flocks):
	frappe.local.demo_lots = []
	closing = [f for f in flocks if f["type"] == "broiler" and f["closes"]]
	newest_company_flock = [f for f in closing if not f["grower"]][-1]
	for f in closing:
		batch = frappe.get_doc("Poultry Batch", f["name"])
		proc_date = add_days(f["start"], BROILER_DAYS + 1)
		weight_g = frappe.db.get_value(
			"Poultry Daily Log",
			{"batch": batch.name, "docstatus": 1},
			"average_body_weight_g",
			order_by="log_date desc",
		)
		received = batch.current_bird_count
		doa = int(received * rng.uniform(0.001, 0.003))
		condemned = int(received * rng.uniform(0.002, 0.006))
		live_kg = round(received * weight_g / 1000 * rng.uniform(0.985, 0.995), 1)  # shrink in transport
		dressed = round(live_kg * rng.uniform(0.715, 0.745), 1)
		fresh, frozen = 0.42, 0.33
		lot = frappe.get_doc(
			{
				"doctype": "Poultry Processing Batch",
				"processing_date": proc_date,
				"poultry_batch": batch.name,
				"site": "Awash Sebat Processing Plant",
				"birds_received": received,
				"doa_count": doa,
				"condemned_count": condemned,
				"live_weight_kg": live_kg,
				"dressed_weight_kg": dressed,
				"halal_slaughter": 1,
				"slaughterman": "Sheikh Abdulkadir Ahmed",
				"ante_mortem_ok": 1,
				"post_mortem_ok": 1,
				"chiller_temp_c": round(rng.uniform(1.8, 3.6), 1),
				"inspector": "Dr. Hanna Tadesse",
				"outputs": [
					{
						"product": "Whole Bird - Fresh",
						"quantity_kg": round(dressed * fresh, 1),
						"pack_count": int(dressed * fresh / 1.6),
						"storage": "Chiller 1 (Fresh)",
						"brand": "Baraka Premium Chicken",
					},
					{
						"product": "Whole Bird - Frozen",
						"quantity_kg": round(dressed * frozen, 1),
						"pack_count": int(dressed * frozen / 1.6),
						"storage": "Frozen Store A",
						"brand": "Baraka Premium Chicken",
					},
					{
						"product": "Breast Fillet",
						"quantity_kg": round(dressed * 0.12, 1),
						"pack_count": int(dressed * 0.12),
						"storage": "Frozen Store A",
						"brand": "Baraka Premium Chicken",
					},
					{
						"product": "Leg Quarter",
						"quantity_kg": round(dressed * 0.10, 1),
						"pack_count": int(dressed * 0.10),
						"storage": "Frozen Store A",
						"brand": "Baraka Premium Chicken",
					},
					{
						"product": "Giblets",
						"quantity_kg": round(dressed * 0.03, 1),
						"storage": "Chiller 1 (Fresh)",
						"brand": "Baraka Premium Chicken",
					},
					{"product": "Offal (to Rendering)", "quantity_kg": round(live_kg * 0.085, 1)},
					{"product": "Feathers (to Rendering)", "quantity_kg": round(live_kg * 0.065, 1)},
					{"product": "Blood (to Rendering)", "quantity_kg": round(live_kg * 0.035, 1)},
				],
			}
		).insert()
		lot.submit()
		frappe.local.demo_lots.append(lot.name)
		f["lot"] = lot.name
		f["processed_on"] = proc_date
		f["delivered"] = (received - doa, round(live_kg / received, 3))
		frappe.db.set_value("Poultry Batch", batch.name, {"status": "Closed", "end_date": proc_date})
		update_occupancy(batch.shed)
		# Render by-products for every lot except the newest company lot, so "Send to Rendering" can be demoed live.
		if f is not newest_company_flock:
			if not frappe.db.exists("Poultry Rendering Batch", {"processing_batch": lot.name}):
				inp = lot.offal_kg + lot.feathers_kg + lot.blood_kg
				frappe.get_doc(
					{
						"doctype": "Poultry Rendering Batch",
						"rendering_date": add_days(proc_date, 1),
						"processing_batch": lot.name,
						"site": "Awash Sebat Rendering Plant",
						"operator": "Abebe Kebede",
						"offal_kg": lot.offal_kg,
						"feathers_kg": lot.feathers_kg,
						"blood_kg": lot.blood_kg,
						"meat_bone_meal_kg": round(
							lot.offal_kg * rng.uniform(0.25, 0.29) + lot.blood_kg * rng.uniform(0.13, 0.17), 1
						),
						"feather_meal_kg": round(lot.feathers_kg * rng.uniform(0.27, 0.32), 1),
						"poultry_oil_kg": round(lot.offal_kg * rng.uniform(0.08, 0.12), 1),
						"cook_hours": round(inp / 900, 1),
						"energy_kwh": round(inp * 0.18),
					}
				).insert().submit()

	# A partial harvest from an active company flock that is on HACCP hold (draft) to show the food-safety gate.
	active = next(
		f
		for f in flocks
		if f["type"] == "broiler" and not f["closes"] and not f["grower"] and f["placed"] == -30
	)
	frappe.get_doc(
		{
			"doctype": "Poultry Processing Batch",
			"processing_date": today(),
			"poultry_batch": active["name"],
			"site": "Awash Sebat Processing Plant",
			"birds_received": 1500,
			"doa_count": 2,
			"condemned_count": 6,
			"live_weight_kg": 2580,
			"dressed_weight_kg": 1880,
			"halal_slaughter": 1,
			"slaughterman": "Sheikh Abdulkadir Ahmed",
			"ante_mortem_ok": 1,
			"post_mortem_ok": 1,
			"chiller_temp_c": 6.2,
			"inspector": "Dr. Hanna Tadesse",
			"food_safety_notes": "Chiller compressor 2 tripped at 07:40. Lot held until carcass core temperature is back at or below 4 °C.",
			"outputs": [
				{
					"product": "Whole Bird - Fresh",
					"quantity_kg": 1880,
					"pack_count": 1170,
					"storage": "Chiller 1 (Fresh)",
					"brand": "Baraka Premium Chicken",
				}
			],
		}
	).insert()
	log(f"{len(closing)} processing lots released, 1 lot on HACCP hold, rendering batches created")


def outgrower_inputs_and_settlements(flocks):
	feed_bag = {k: v[1] for k, v in FEEDS.items()}
	for f in flocks:
		if f["type"] != "broiler" or not f["grower"]:
			continue
		farmer = frappe.local.demo_farmers[f["grower"]]
		batch = frappe.get_doc("Poultry Batch", f["name"])
		officer = frappe.db.get_value("Poultry Farmer", farmer, "field_officer")

		def issue(date, itype, desc, qty, uom, rate, recoverable=1, item=None):
			frappe.get_doc(
				{
					"doctype": "Poultry Outgrower Input Issue",
					"item": item,
					"issue_date": date,
					"farmer": farmer,
					"poultry_batch": batch.name,
					"input_type": itype,
					"description": desc,
					"quantity": qty,
					"uom": uom,
					"rate": rate,
					"recoverable": recoverable,
					"issued_by": officer,
				}
			).insert().submit()

		issue(f["start"], "Day-old Chicks", "Cobb 500 day-old chicks", batch.initial_bird_count, "Birds", 110)
		feed = frappe.db.sql(
			"""select feed_item, sum(feed_consumed_kg) kg, min(log_date) d from `tabPoultry Daily Log`
			where batch=%s and docstatus=1 group by feed_item order by d""",
			batch.name,
			as_dict=True,
		)
		for row in feed:
			issue(
				row.d,
				"Feed",
				FEEDS[row.feed_item][0],
				max(1, round(row.kg / 25)),
				"Bag (25 kg)",
				feed_bag[row.feed_item],
				item=row.feed_item,
			)
		issue(
			f["start"],
			"Vaccine & Medicine",
			"Vaccines and vitamins pack",
			batch.initial_bird_count,
			"Dose",
			6,
			item=VACCINE_PACK,
		)
		issue(
			add_days(f["start"], 14),
			"Technical / Vet Visit",
			"BIOS field vet visit (free under the scheme)",
			1,
			"Visit",
			0,
			recoverable=0,
		)

		# Settle all processed outgrower flocks except the most recent one (left pending for the demo).
		if f.get("lot") and f["grower"] != "Zahra Abdu":
			birds, avg = f["delivered"]
			st = frappe.get_doc(
				{
					"doctype": "Poultry Outgrower Settlement",
					"settlement_date": add_days(f["processed_on"], 2),
					"poultry_batch": batch.name,
					"birds_delivered": birds,
					"avg_weight_kg": avg,
					"payment_method": rng.choice(["Telebirr", "CBE Birr", "Bank Transfer"]),
				}
			).insert()
			st.submit()
			# Pay every settlement except Amina's, which is left for a live "Record Payment" in the demo.
			if f["grower"] != "Amina Hassen":
				from ob_poultry.poultry.accounting import make_settlement_payment

				pe = make_settlement_payment(st.name)
				pe.posting_date = pe.reference_date = add_days(st.settlement_date, 3)
				pe.reference_no = f"{st.payment_method or 'Transfer'}-{st.name[-5:]}"
				pe.insert()
				pe.submit()
	log("BIOS input issues and settlements created")


def cold_chain_logs():
	rooms = {name: (lo, hi) for name, _, lo, hi, _ in COLD_ROOMS}
	breaches = {
		("Chiller 1 (Fresh)", 9, 14): (
			6.8,
			"Power cut 13:20. Standby generator started at 13:35; doors kept closed. Product core temp checked, back to 3.1 °C by 15:00.",
		),
		("Frozen Store A", 18, 2): (
			-14.5,
			"Door left ajar after night loading. Closed, staff briefed; product re-checked at -19 °C after 2 hours.",
		),
		("Reefer Truck 01", 4, 10): (
			5.9,
			"Long unloading stop in Adama. Driver reminded of 20-minute door-open limit.",
		),
	}
	start = get_datetime(D(-30))
	count = 0
	for back in range(30, -1, -1):
		for hour in (2, 6, 10, 14, 18, 22):
			for room, (lo, hi) in rooms.items():
				if room == "Reefer Truck 01" and hour not in (6, 10, 14):
					continue
				ts = add_to_date(start, days=30 - back, hours=hour)
				if ts > frappe.utils.now_datetime():
					continue
				mid = (lo + hi) / 2
				temp = round(rng.uniform(mid - (hi - lo) * 0.3, mid + (hi - lo) * 0.3), 1)
				corrective = None
				key = (room, back, hour)
				if key in breaches:
					temp, corrective = breaches[key]
				frappe.get_doc(
					{
						"doctype": "Poultry Cold Chain Log",
						"cold_room": room,
						"reading_time": ts,
						"temperature_c": temp,
						"humidity_pct": round(rng.uniform(78, 92)) if hi > 0 else None,
						"recorded_by": "Cold store attendant",
						"corrective_action": corrective,
					}
				).insert()
				count += 1
	log(f"{count} cold chain readings created (3 breaches with corrective actions)")


def waste_recovery_logs():
	for f_back in (-56, -31, -6):
		frappe.get_doc(
			{
				"doctype": "Poultry Waste Recovery Log",
				"log_date": D(f_back),
				"stream": "Litter to Organic Fertilizer",
				"site": "Awash Sebat Broiler Farm",
				"input_description": "Broiler litter after house clean-out",
				"input_qty": rng.randint(38000, 46000),
				"input_uom": "kg",
				"output_description": "Birnihigo organic fertilizer",
				"output_qty": rng.randint(560, 690),
				"output_uom": "bags (50 kg)",
				"notes": "Composted 21 days, sold to Amibara irrigation farmers",
			}
		).insert()
	for back in range(28, 0, -7):
		frappe.get_doc(
			{
				"doctype": "Poultry Waste Recovery Log",
				"log_date": D(-back),
				"stream": "Biogas",
				"site": "Awash Sebat Processing Plant",
				"input_description": "Processing wastewater sludge and blood water",
				"input_qty": rng.randint(35, 48),
				"input_uom": "m3",
				"output_description": "Biogas to scalding boiler",
				"output_qty": rng.randint(520, 700),
				"output_uom": "m3",
			}
		).insert()
		frappe.get_doc(
			{
				"doctype": "Poultry Waste Recovery Log",
				"log_date": D(-back + 1),
				"stream": "Wastewater Treatment",
				"site": "Awash Sebat Processing Plant",
				"input_description": "Plant effluent (membrane bioreactor)",
				"input_qty": rng.randint(260, 320),
				"input_uom": "m3",
				"output_description": "Treated water reused for cleaning yards",
				"output_qty": rng.randint(200, 250),
				"output_uom": "m3",
			}
		).insert()
	log("Waste recovery logs created")


def egg_sales(flocks):
	try:
		if not frappe.db.exists("Customer", "Awash Bakery & Hotel Supplies"):
			frappe.get_doc(
				{
					"doctype": "Customer",
					"customer_name": "Awash Bakery & Hotel Supplies",
					"customer_type": "Company",
				}
			).insert()
		breeder = next(f["name"] for f in flocks if f["type"] == "breeder")
		for back in (20, 13, 6):
			frappe.get_doc(
				{
					"doctype": "Poultry Egg Sale",
					"batch": breeder,
					"customer": "Awash Bakery & Hotel Supplies",
					"sale_date": D(-back),
					"items": [
						{"grade": "Table Egg", "quantity": 1800, "rate": 14},
						{"grade": "Cracked Egg", "quantity": 300, "rate": 8},
					],
				}
			).insert().submit()
		log("Table-egg sales created")
	except Exception as e:
		log(f"Egg sales skipped: {e}")
