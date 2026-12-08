from frappe import _


def get_data():
	return {
		"fieldname": "farmer",
		"non_standard_fieldnames": {},
		"transactions": [
			{"label": _("Flocks"), "items": ["Poultry Batch"]},
			{"label": _("BIOS"), "items": ["Poultry Outgrower Input Issue", "Poultry Outgrower Settlement"]},
		],
	}
