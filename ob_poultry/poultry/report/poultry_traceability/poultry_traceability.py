"""Trace a processing lot back to its parent flock, or a broiler flock forward to its lots.

Chain: Parent (breeder) flock -> Hatch -> Chick Transfer -> Broiler flock (vaccinations, feed)
-> Processing lot (Halal/HACCP, outputs) -> Cold chain readings -> Rendering.
"""

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.processing_batch and not filters.poultry_batch:
		return get_columns(), [], _("Choose a Processing Lot or a Broiler Flock to trace."), None, None

	tracer = Tracer()
	if filters.processing_batch:
		lot = frappe.get_doc("Poultry Processing Batch", filters.processing_batch)
		tracer.trace_lot(lot)
	else:
		batch = frappe.get_doc("Poultry Batch", filters.poultry_batch)
		tracer.trace_flock(batch, include_lots=True)
	return get_columns(), tracer.rows, None, None, tracer.summary()


def get_columns():
	return [
		{"label": _("Stage"), "fieldname": "stage", "fieldtype": "Data", "width": 320},
		{"label": _("Document Type"), "fieldname": "ref_doctype", "fieldtype": "Data", "hidden": 1},
		{
			"label": _("Reference"),
			"fieldname": "reference",
			"fieldtype": "Dynamic Link",
			"options": "ref_doctype",
			"width": 170,
		},
		{"label": _("Date"), "fieldname": "date", "fieldtype": "Date", "width": 100},
		{"label": _("Details"), "fieldname": "details", "fieldtype": "Data", "width": 520},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 110},
	]


class Tracer:
	def __init__(self):
		self.rows = []
		self.counts = frappe._dict(parent_flocks=0, hatches=0, vaccinations=0, breaches=0, lots=0)

	def add(self, stage, doctype=None, name=None, date=None, details="", status="", parent=None, level=0):
		self.rows.append(
			{
				"stage": stage,
				"ref_doctype": doctype,
				"reference": name,
				"date": date,
				"details": details,
				"status": status,
				"parent_stage": parent,
				"level": level,
				"indent": level,
			}
		)
		return stage

	# ---------------------------------------------------------------- lot
	def trace_lot(self, lot):
		self.counts.lots += 1
		root = self.add(
			_("Processing Lot {0}").format(lot.lot_number),
			lot.doctype,
			lot.name,
			lot.processing_date,
			_(
				"{0} birds processed, {1} kg dressed ({2}% dressing). Halal: {3}. Chiller {4} °C. Inspector: {5}"
			).format(
				lot.birds_processed,
				flt(lot.dressed_weight_kg, 1),
				flt(lot.dressing_pct, 1),
				_("Yes") if lot.halal_slaughter else _("No"),
				lot.chiller_temp_c if lot.chiller_temp_c is not None else "-",
				lot.inspector or "-",
			),
			lot.haccp_status if lot.docstatus != 1 else "Released",
		)
		self.lot_outputs(lot, root)
		self.lot_cold_chain(lot, root)
		self.lot_rendering(lot, root)
		batch = frappe.get_doc("Poultry Batch", lot.poultry_batch)
		self.trace_flock(batch, parent=root, level=1)

	def lot_outputs(self, lot, parent):
		if not lot.outputs:
			return
		node = self.add(
			_("Products & Storage"),
			parent=parent,
			level=1,
			details=_("{0} kg total output").format(flt(lot.total_output_kg, 1)),
		)
		for row in lot.outputs:
			parts = [_("{0} kg").format(flt(row.quantity_kg, 1))]
			if row.pack_count:
				parts.append(_("{0} packs").format(row.pack_count))
			if row.brand:
				parts.append(row.brand)
			if row.storage:
				parts.append(_("stored in {0}").format(row.storage))
			self.add(row.product, None, None, lot.processing_date, ", ".join(parts), parent=node, level=2)

	def lot_cold_chain(self, lot, parent):
		rooms = sorted({row.storage for row in lot.outputs if row.storage})
		if not rooms:
			return
		logs = frappe.get_all(
			"Poultry Cold Chain Log",
			filters={
				"cold_room": ["in", rooms],
				"reading_time": ["between", [getdate(lot.processing_date), add_days(lot.processing_date, 7)]],
			},
			fields=["name", "cold_room", "reading_time", "temperature_c", "status", "corrective_action"],
			order_by="reading_time asc",
		)
		breaches = [log for log in logs if log.status == "Breach"]
		self.counts.breaches += len(breaches)
		node = self.add(
			_("Cold Chain (7 days after processing)"),
			parent=parent,
			level=1,
			details=_("{0} readings across {1}; {2} breach(es)").format(
				len(logs), ", ".join(rooms), len(breaches)
			),
			status="Breach" if breaches else "OK",
		)
		for log in breaches or logs[-3:]:
			self.add(
				f"{log.cold_room} @ {frappe.utils.format_datetime(log.reading_time, 'dd-MM HH:mm')}",
				"Poultry Cold Chain Log",
				log.name,
				getdate(log.reading_time),
				_("{0} °C{1}").format(
					log.temperature_c, (" - " + log.corrective_action) if log.corrective_action else ""
				),
				log.status,
				parent=node,
				level=2,
			)

	def lot_rendering(self, lot, parent):
		for r in frappe.get_all(
			"Poultry Rendering Batch",
			filters={"processing_batch": lot.name, "docstatus": 1},
			fields=["name", "rendering_date", "total_input_kg", "total_output_kg", "recovery_pct"],
		):
			self.add(
				_("By-product Rendering"),
				"Poultry Rendering Batch",
				r.name,
				r.rendering_date,
				_("{0} kg offal/feathers/blood in, {1} kg meal & oil out ({2}% recovery)").format(
					flt(r.total_input_kg, 1), flt(r.total_output_kg, 1), flt(r.recovery_pct, 1)
				),
				parent=parent,
				level=1,
			)

	# ---------------------------------------------------------------- flock
	def trace_flock(self, batch, parent=None, level=0, include_lots=False):
		mortality_pct = (
			flt(batch.total_mortality) / batch.initial_bird_count * 100 if batch.initial_bird_count else 0
		)
		grower = (
			_("Outgrower {0}").format(
				frappe.db.get_value("Poultry Farmer", batch.farmer, "farmer_name") or batch.farmer
			)
			if batch.flock_source == "Contract"
			else _("Company farm")
		)
		node = self.add(
			_("Broiler Flock {0}").format(batch.name),
			batch.doctype,
			batch.name,
			batch.start_date,
			_("{0}, shed {1}{2}. Breed {3}. {4} placed, {5}% mortality, FCR {6}").format(
				grower,
				batch.shed,
				f" ({batch.site})" if batch.get("site") else "",
				batch.breed,
				batch.initial_bird_count,
				flt(mortality_pct, 2),
				flt(batch.fcr, 3),
			),
			batch.status,
			parent=parent,
			level=level,
		)
		self.flock_vaccinations(batch, node, level + 1)
		self.flock_feed(batch, node, level + 1)
		self.flock_origin(batch, node, level + 1)
		if include_lots:
			for name in frappe.get_all(
				"Poultry Processing Batch",
				filters={"poultry_batch": batch.name, "docstatus": ["<", 2]},
				pluck="name",
			):
				lot = frappe.get_doc("Poultry Processing Batch", name)
				self.counts.lots += 1
				lot_node = self.add(
					_("Processing Lot {0}").format(lot.lot_number),
					lot.doctype,
					lot.name,
					lot.processing_date,
					_("{0} birds, {1} kg dressed").format(lot.birds_processed, flt(lot.dressed_weight_kg, 1)),
					"Released" if lot.docstatus == 1 else lot.haccp_status,
					parent=node,
					level=level + 1,
				)
				self.lot_outputs(lot, lot_node)
				self.lot_cold_chain(lot, lot_node)

	def flock_vaccinations(self, batch, parent, level):
		records = frappe.get_all(
			"Poultry Vaccination Record",
			filters={"batch": batch.name},
			fields=["name", "vaccine_name", "dose", "date_given", "administered_by"],
			order_by="date_given asc",
		)
		self.counts.vaccinations += len(records)
		node = self.add(
			_("Vaccinations"), parent=parent, level=level, details=_("{0} recorded").format(len(records))
		)
		for r in records:
			self.add(
				r.vaccine_name,
				"Poultry Vaccination Record",
				r.name,
				r.date_given,
				_("Dose: {0}. By: {1}").format(r.dose or "-", r.administered_by or "-"),
				parent=node,
				level=level + 1,
			)

	def flock_feed(self, batch, parent, level):
		feed = frappe.db.sql(
			"""select feed_item, sum(feed_consumed_kg) kg, min(log_date) first, max(log_date) last
			from `tabPoultry Daily Log` where batch=%s and docstatus=1 and feed_consumed_kg > 0
			group by feed_item order by first""",
			batch.name,
			as_dict=True,
		)
		node = self.add(
			_("Feed Consumed"),
			parent=parent,
			level=level,
			details=_("{0} kg total, from {1} daily logs").format(
				flt(sum(flt(f.kg) for f in feed), 1),
				frappe.db.count("Poultry Daily Log", {"batch": batch.name, "docstatus": 1}),
			),
		)
		for f in feed:
			formula = frappe.db.get_value("Poultry Feed Formula", {"feed_item": f.feed_item}, "name")
			self.add(
				f.feed_item or _("(no item)"),
				"Poultry Feed Formula" if formula else None,
				formula,
				f.first,
				_("{0} kg, {1} to {2}").format(flt(f.kg, 1), f.first, f.last),
				parent=node,
				level=level + 1,
			)

	def flock_origin(self, batch, parent, level):
		transfers = frappe.get_all(
			"Poultry Chick Transfer",
			filters={"batch": batch.name, "docstatus": 1},
			fields=["name", "hatch", "transfer_date", "quantity"],
		)
		if not transfers:
			self.add(
				_("Chick Origin"),
				parent=parent,
				level=level,
				details=batch.source or _("No chick transfer recorded"),
			)
			return
		for t in transfers:
			hatch = frappe.get_doc("Poultry Hatch", t.hatch)
			self.counts.hatches += 1
			hatchability = (
				flt(hatch.actual_chicks) / hatch.eggs_set * 100
				if hatch.eggs_set and hatch.actual_chicks
				else 0
			)
			node = self.add(
				_("Hatch {0}").format(hatch.name),
				"Poultry Hatch",
				hatch.name,
				hatch.hatch_date or hatch.setting_date,
				_(
					"{0} chicks transferred on {1}. Hatchery {2}: {3} eggs set, {4} chicks ({5}% hatchability)"
				).format(
					t.quantity,
					t.transfer_date,
					hatch.hatchery,
					hatch.eggs_set,
					hatch.actual_chicks or 0,
					flt(hatchability, 1),
				),
				parent=parent,
				level=level,
			)
			if hatch.parent_flock:
				pf = frappe.get_doc("Poultry Batch", hatch.parent_flock)
				self.counts.parent_flocks += 1
				self.add(
					_("Parent Flock {0}").format(pf.name),
					"Poultry Batch",
					pf.name,
					pf.start_date,
					_("Breeder flock, breed {0}, shed {1}. {2} hens / {3} cocks").format(
						pf.breed, pf.shed, pf.female_bird_count or "-", pf.male_bird_count or "-"
					),
					pf.status,
					parent=node,
					level=level + 1,
				)
			else:
				self.add(
					_("Egg Source"), parent=node, level=level + 1, details=hatch.egg_source or _("Unknown")
				)

	def summary(self):
		c = self.counts
		return [
			{"label": _("Processing Lots"), "value": c.lots, "indicator": "blue"},
			{"label": _("Hatches"), "value": c.hatches, "indicator": "blue"},
			{"label": _("Parent Flocks"), "value": c.parent_flocks, "indicator": "blue"},
			{"label": _("Vaccinations"), "value": c.vaccinations, "indicator": "green"},
			{
				"label": _("Cold Chain Breaches"),
				"value": c.breaches,
				"indicator": "red" if c.breaches else "green",
			},
		]
