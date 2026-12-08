from itertools import pairwise

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class PoultryGrowingChargeScheme(Document):
	def validate(self):
		for i, row in enumerate(self.rates, start=1):
			if row.max_weight_g and row.max_weight_g <= row.min_weight_g:
				frappe.throw(
					_("Row #{0}: Max Weight ({1}) must be greater than Min Weight ({2})").format(
						i, row.max_weight_g, row.min_weight_g
					)
				)
			if flt(row.rate_per_kg) <= 0:
				frappe.throw(_("Row #{0}: Rate per kg must be greater than zero").format(i))
		self.validate_brackets()

	def validate_brackets(self):
		"""Brackets must not overlap, leave gaps (whole grams), or have an open end anywhere but last."""
		rows = sorted(self.rates, key=lambda r: flt(r.min_weight_g))
		for prev, nxt in pairwise(rows):
			if not prev.max_weight_g:
				frappe.throw(
					_("Only the highest bracket can be left without a Max Weight (bracket from {0}g)").format(
						prev.min_weight_g
					)
				)
			# A shared boundary (0-1500g then 1500g+) is fine: the lower bracket wins at exactly 1500g.
			if flt(nxt.min_weight_g) < flt(prev.max_weight_g):
				frappe.throw(
					_("Brackets overlap: {0}-{1}g and {2}g onwards").format(
						prev.min_weight_g, prev.max_weight_g, nxt.min_weight_g
					)
				)
			if flt(nxt.min_weight_g) - flt(prev.max_weight_g) > 1:
				frappe.throw(
					_("Gap between brackets: no rate for weights between {0}g and {1}g").format(
						prev.max_weight_g, nxt.min_weight_g
					)
				)

	def get_rate_for_weight(self, weight_g):
		weight_g = flt(weight_g)
		for row in self.rates:
			if weight_g >= row.min_weight_g and (not row.max_weight_g or weight_g <= row.max_weight_g):
				return row.rate_per_kg
		frappe.throw(_("No rate bracket in scheme {0} covers a weight of {1}g").format(self.name, weight_g))
