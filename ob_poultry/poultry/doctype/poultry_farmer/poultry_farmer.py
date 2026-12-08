import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate

# Ethiopian national youth policy definition.
YOUTH_MIN_AGE = 15
YOUTH_MAX_AGE = 29


class PoultryFarmer(Document):
	def validate(self):
		self.is_youth = 1 if self.date_of_birth and YOUTH_MIN_AGE <= self.age() <= YOUTH_MAX_AGE else 0
		if self.date_of_birth and getdate(self.date_of_birth) > getdate(nowdate()):
			frappe.throw(_("Date of Birth cannot be in the future"))
		if self.house_capacity is not None and self.house_capacity < 0:
			frappe.throw(_("House Capacity cannot be negative"))
		self.validate_unique_phone()

	def age(self):
		dob, today = getdate(self.date_of_birth), getdate(nowdate())
		return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

	def validate_unique_phone(self):
		if not self.phone:
			return
		other = frappe.db.get_value(
			"Poultry Farmer", {"phone": self.phone, "name": ["!=", self.name or ""]}, "farmer_name"
		)
		if other:
			frappe.throw(_("Phone {0} is already registered to outgrower {1}").format(self.phone, other))

	def on_update(self):
		self.sync_supplier()

	def sync_supplier(self):
		"""Every outgrower is also an ERPNext Supplier, so settlements can be paid through Accounts."""
		group = frappe.db.get_single_value("Poultry Settings", "outgrower_supplier_group")
		if not group:
			group = "BIOS Outgrowers"
			if not frappe.db.exists("Supplier Group", group):
				frappe.get_doc(
					{
						"doctype": "Supplier Group",
						"supplier_group_name": group,
						"parent_supplier_group": "All Supplier Groups",
					}
				).insert(ignore_permissions=True)
		if self.supplier and frappe.db.exists("Supplier", self.supplier):
			if frappe.db.get_value("Supplier", self.supplier, "supplier_name") != self.farmer_name:
				frappe.db.set_value("Supplier", self.supplier, "supplier_name", self.farmer_name)
			frappe.db.set_value("Supplier", self.supplier, "disabled", 0 if self.is_active else 1)
			return
		supplier = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": self.farmer_name,
				"supplier_group": group,
				"supplier_type": "Individual",
				"country": frappe.db.get_default("country"),
				"mobile_no": self.phone,
				"supplier_details": _("BIOS outgrower {0}").format(self.name),
				"disabled": 0 if self.is_active else 1,
			}
		).insert(ignore_permissions=True)
		self.db_set("supplier", supplier.name)
