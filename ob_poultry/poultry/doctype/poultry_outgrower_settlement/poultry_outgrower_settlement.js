frappe.ui.form.on("Poultry Outgrower Settlement", {
	setup(frm) {
		frm.set_query("poultry_batch", () => ({ filters: { flock_source: "Contract" } }));
	},
	refresh(frm) {
		if (frm.doc.docstatus === 1 && frm.doc.journal_entry && frm.doc.payment_status !== "Paid") {
			frm.add_custom_button(__("Record Payment"), () => {
				frappe.call({
					method: "ob_poultry.poultry.accounting.make_settlement_payment",
					args: { settlement: frm.doc.name },
					freeze: true,
					callback: (r) => {
						const doc = frappe.model.sync(r.message)[0];
						frappe.set_route("Form", doc.doctype, doc.name);
					},
				});
			}).addClass("btn-primary");
		}
		if (frm.doc.journal_entry) {
			frm.add_custom_button(
				__("Journal Entry"),
				() => frappe.set_route("Form", "Journal Entry", frm.doc.journal_entry),
				__("View"),
			);
			frm.add_custom_button(
				__("Outgrower Ledger"),
				() =>
					frappe.db.get_value("Poultry Farmer", frm.doc.farmer, "supplier").then(({ message }) =>
						frappe.set_route("query-report", "General Ledger", {
							party_type: "Supplier",
							party: [message.supplier],
							group_by: "Group by Voucher (Consolidated)",
						}),
					),
				__("View"),
			);
		}
		if (frm.doc.payment_status) {
			const color = { Paid: "green", "Partly Paid": "orange", Unpaid: "red" }[frm.doc.payment_status];
			frm.dashboard.set_headline_alert(
				`<span class="indicator ${color}">${__("Payment")}: ${__(frm.doc.payment_status)} (${format_currency(frm.doc.paid_amount || 0)} / ${format_currency(frm.doc.net_payable)})</span>`,
			);
		}
	},
	poultry_batch(frm) {
		if (!frm.doc.poultry_batch || frm.doc.docstatus) return;
		frappe.db
			.get_value("Poultry Processing Batch", { poultry_batch: frm.doc.poultry_batch, docstatus: 1 }, [
				"birds_received",
				"doa_count",
				"live_weight_kg",
			])
			.then(({ message }) => {
				if (!message || !message.birds_received) return;
				const delivered = message.birds_received - (message.doa_count || 0);
				frm.set_value("birds_delivered", delivered);
				frm.set_value("avg_weight_kg", flt(message.live_weight_kg / message.birds_received, 3));
				frappe.show_alert({
					message: __("Filled from the flock's processing lot"),
					indicator: "green",
				});
			});
	},
});
