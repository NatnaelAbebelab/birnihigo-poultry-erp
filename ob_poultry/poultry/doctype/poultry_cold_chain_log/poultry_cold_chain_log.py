import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class PoultryColdChainLog(Document):
	def validate(self):
		room = frappe.db.get_value(
			"Poultry Cold Room", self.cold_room, ["site", "min_temp_c", "max_temp_c"], as_dict=True
		)
		if room:
			self.site, self.min_temp_c, self.max_temp_c = room.site, room.min_temp_c, room.max_temp_c
		in_range = flt(self.min_temp_c) <= flt(self.temperature_c) <= flt(self.max_temp_c)
		self.status = "OK" if in_range else "Breach"
		if self.status == "Breach" and not self.corrective_action:
			frappe.throw(
				_(
					"{0} °C is outside the allowed range for {1} ({2} to {3} °C). Record the corrective action taken."
				).format(self.temperature_c, self.cold_room, self.min_temp_c, self.max_temp_c),
				title=_("Temperature Breach"),
			)
