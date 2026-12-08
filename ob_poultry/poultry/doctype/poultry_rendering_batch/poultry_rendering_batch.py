import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class PoultryRenderingBatch(Document):
	def validate(self):
		self.total_input_kg = flt(self.offal_kg) + flt(self.feathers_kg) + flt(self.blood_kg)
		self.total_output_kg = (
			flt(self.meat_bone_meal_kg) + flt(self.feather_meal_kg) + flt(self.poultry_oil_kg)
		)
		if self.total_input_kg <= 0:
			frappe.throw(_("Enter the by-product input (offal, feathers or blood)"))
		if self.total_output_kg > self.total_input_kg:
			frappe.throw(
				_("Total Output ({0} kg) cannot exceed Total Input ({1} kg)").format(
					self.total_output_kg, self.total_input_kg
				)
			)
		self.recovery_pct = self.total_output_kg / self.total_input_kg * 100
