from frappe import _


def get_data():
	return {
		"fieldname": "poultry_batch",
		"non_standard_fieldnames": {
			"Poultry Daily Log": "batch",
			"Poultry Egg Sale": "batch",
			"Poultry Vaccination Due": "batch",
			"Poultry Vaccination Record": "batch",
			"Poultry Chick Transfer": "batch",
		},
		"transactions": [
			{"label": _("Daily"), "items": ["Poultry Daily Log", "Poultry Egg Sale"]},
			{"label": _("Health"), "items": ["Poultry Vaccination Due", "Poultry Vaccination Record"]},
			{"label": _("Origin & Harvest"), "items": ["Poultry Chick Transfer", "Poultry Processing Batch"]},
			{"label": _("BIOS"), "items": ["Poultry Outgrower Input Issue", "Poultry Outgrower Settlement"]},
		],
	}
