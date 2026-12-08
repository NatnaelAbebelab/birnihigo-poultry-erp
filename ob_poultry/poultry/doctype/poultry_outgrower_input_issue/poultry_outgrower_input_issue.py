import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from ob_poultry.poultry import accounting


class PoultryOutgrowerInputIssue(Document):
	def validate(self):
		if flt(self.quantity) <= 0:
			frappe.throw(_("Quantity must be greater than zero"))
		self.set_defaults_from_settings()
		self.amount = flt(self.quantity) * flt(self.rate)
		if self.poultry_batch:
			batch_farmer = frappe.db.get_value("Poultry Batch", self.poultry_batch, "farmer")
			if batch_farmer != self.farmer:
				frappe.throw(
					_("Flock {0} is not placed with outgrower {1}").format(self.poultry_batch, self.farmer)
				)

	def set_defaults_from_settings(self):
		item, store = accounting.default_input_item_and_store(self.input_type)
		if not self.item and item:
			self.item = item
		if self.item and not self.source_warehouse and store:
			self.source_warehouse = store
		if self.item and not self.rate:
			rate = flt(frappe.db.get_value("Item", self.item, "valuation_rate"))
			if self.uom == "Bag (25 kg)":
				rate *= 25
			self.rate = rate

	def on_submit(self):
		self.db_set("stock_entry", accounting.issue_outgrower_input(self))

	def on_cancel(self):
		accounting.cancel_linked("Stock Entry", self.stock_entry)
