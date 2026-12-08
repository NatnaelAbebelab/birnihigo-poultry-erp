import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class PoultryColdRoom(Document):
	def validate(self):
		if flt(self.min_temp_c) > flt(self.max_temp_c):
			frappe.throw(_("Min Temperature cannot be higher than Max Temperature"))
		if self.capacity_kg is not None and flt(self.capacity_kg) < 0:
			frappe.throw(_("Capacity cannot be negative"))
		self.ensure_warehouse()

	def ensure_warehouse(self):
		if self.warehouse:
			return
		company = frappe.db.get_single_value("Poultry Settings", "company")
		if not company:
			return
		abbr = frappe.get_cached_value("Company", company, "abbr")
		name = f"{self.cold_room_name} - {abbr}"
		if not frappe.db.exists("Warehouse", name):
			parent = frappe.db.get_value(
				"Warehouse", {"company": company, "is_group": 1, "parent_warehouse": ["in", ["", None]]}
			)
			frappe.get_doc(
				{
					"doctype": "Warehouse",
					"warehouse_name": self.cold_room_name,
					"company": company,
					"parent_warehouse": parent,
				}
			).insert(ignore_permissions=True)
		self.warehouse = name
