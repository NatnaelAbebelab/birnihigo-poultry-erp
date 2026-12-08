import frappe

from ob_poultry.poultry.doctype.poultry_shed.poultry_shed import update_occupancy


def execute():
	"""Fill the new shed occupancy fields and create ERPNext Suppliers for existing outgrowers."""
	for shed in frappe.get_all("Poultry Shed", pluck="name"):
		update_occupancy(shed)
	if not frappe.db.has_column("Poultry Farmer", "supplier"):
		return
	for name in frappe.get_all("Poultry Farmer", filters={"supplier": ["in", ["", None]]}, pluck="name"):
		frappe.get_doc("Poultry Farmer", name).sync_supplier()
