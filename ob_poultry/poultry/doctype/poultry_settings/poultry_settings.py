import frappe
from frappe import _
from frappe.model.document import Document

from ob_poultry.poultry import setup_defaults


class PoultrySettings(Document):
	def validate(self):
		setup_defaults.validate_approval_matrix(self)
		if len({row.product for row in self.product_items}) != len(self.product_items):
			frappe.throw(_("Each processing product can be mapped to only one item"))

	@frappe.whitelist()
	def create_default_masters(self):
		frappe.only_for(("System Manager", "Poultry Manager"))
		created = setup_defaults.create_default_masters(self)
		return created

	@frappe.whitelist()
	def apply_approval_workflows(self):
		frappe.only_for(("System Manager", "Poultry Manager"))
		self.save()
		return setup_defaults.apply_approval_workflows(self)

	@frappe.whitelist()
	def load_default_approval_matrix(self):
		setup_defaults.load_default_approval_matrix(self)
		self.save()
