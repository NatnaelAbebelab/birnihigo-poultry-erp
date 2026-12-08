import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from ob_poultry.poultry import accounting

# Critical control point for carcass chilling (HACCP): core temperature at or below this.
MAX_CHILLER_TEMP_C = 4.0

RENDERING_PRODUCTS = {
	"Offal (to Rendering)": "offal_kg",
	"Feathers (to Rendering)": "feathers_kg",
	"Blood (to Rendering)": "blood_kg",
}


class PoultryProcessingBatch(Document):
	def validate(self):
		self.set_lot_number()
		self.validate_intake()
		self.compute_intake()
		self.compute_yield()
		self.compute_outputs()
		self.compute_haccp_status()

	def set_lot_number(self):
		if self.lot_number:
			return
		# PROC-2026-00012 processed 2026-12-08 -> BRK-261208-00012; an amendment PROC-2026-00012-1 -> BRK-261208-00012-1
		seq = "-".join((self.name or "").split("-")[2:]) or (self.name or "")
		self.lot_number = "BRK-{}-{}".format(getdate(self.processing_date).strftime("%y%m%d"), seq)

	def validate_intake(self):
		if not self.birds_received or self.birds_received <= 0:
			frappe.throw(_("Birds Received must be greater than zero"))
		removed = (self.doa_count or 0) + (self.condemned_count or 0)
		if removed > self.birds_received:
			frappe.throw(
				_("Dead on Arrival + Condemned ({0}) cannot exceed Birds Received ({1})").format(
					removed, self.birds_received
				)
			)
		if flt(self.dressed_weight_kg) > flt(self.live_weight_kg):
			frappe.throw(_("Dressed Weight cannot exceed Live Weight"))
		if self.poultry_batch:
			batch = frappe.db.get_value(
				"Poultry Batch", self.poultry_batch, ["current_bird_count", "breed_type"], as_dict=True
			)
			if (
				batch
				and batch.current_bird_count is not None
				and self.birds_received > batch.current_bird_count
			):
				frappe.throw(
					_("Birds Received ({0}) is more than the live bird count of flock {1} ({2})").format(
						self.birds_received, self.poultry_batch, batch.current_bird_count
					)
				)

	def compute_intake(self):
		self.birds_processed = self.birds_received - (self.doa_count or 0) - (self.condemned_count or 0)
		self.avg_live_weight_kg = flt(self.live_weight_kg) / self.birds_received if self.birds_received else 0
		self.condemned_pct = (
			(self.condemned_count or 0) / self.birds_received * 100 if self.birds_received else 0
		)

	def compute_yield(self):
		self.dressing_pct = (
			flt(self.dressed_weight_kg) / flt(self.live_weight_kg) * 100 if flt(self.live_weight_kg) else 0
		)

	def compute_outputs(self):
		totals = dict.fromkeys(RENDERING_PRODUCTS.values(), 0.0)
		total = 0.0
		for row in self.outputs:
			total += flt(row.quantity_kg)
			field = RENDERING_PRODUCTS.get(row.product)
			if field:
				totals[field] += flt(row.quantity_kg)
		self.total_output_kg = total
		for field, value in totals.items():
			self.set(field, value)

	def compute_haccp_status(self):
		chiller_ok = (
			self.chiller_temp_c is not None
			and self.chiller_temp_c != ""
			and flt(self.chiller_temp_c) <= MAX_CHILLER_TEMP_C
		)
		self.haccp_status = "Pass" if (self.ante_mortem_ok and self.post_mortem_ok and chiller_ok) else "Fail"

	def before_submit(self):
		if self.haccp_status != "Pass":
			frappe.throw(
				_(
					"Lot {0} cannot be released: HACCP checks failed. Both inspections must pass and the chiller must be at or below {1} °C."
				).format(self.lot_number, MAX_CHILLER_TEMP_C),
				title=_("HACCP Hold"),
			)

	def on_submit(self):
		self.db_set("stock_entry", accounting.receive_processing_outputs(self))

	def on_cancel(self):
		accounting.cancel_linked("Stock Entry", self.stock_entry)
