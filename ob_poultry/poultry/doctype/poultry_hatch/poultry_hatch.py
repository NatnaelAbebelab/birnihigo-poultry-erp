import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class PoultryHatch(Document):
	def validate(self):
		self.validate_parent_flock()
		if self.standard_hatchability_pct:
			self.estimated_chicks = round(flt(self.eggs_set) * flt(self.standard_hatchability_pct) / 100)
		else:
			self.estimated_chicks = None

	def validate_parent_flock(self):
		if self.egg_source != "Own Parent Stock":
			self.parent_flock = None
			return
		if (
			self.parent_flock
			and frappe.db.get_value("Poultry Batch", self.parent_flock, "breed_type") != "Breeder"
		):
			frappe.throw(_("Parent Flock {0} must be a Breeder flock").format(self.parent_flock))
