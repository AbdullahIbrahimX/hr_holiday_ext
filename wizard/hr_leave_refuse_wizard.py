from odoo import api, fields, models, _
from odoo.tools import html_escape

class HrLeave(models.Model):
    _inherit = "hr.leave"

    refuse_reason = fields.Text(
        string="Refuse Reason",
        copy=False,
        help="Reason provided by the manager when the time off was refused."
    )

    def action_open_refuse_wizard(self):
        """Open the modal wizard to capture refusal reason."""
        self.ensure_one()
        return {
            "name": _("Refuse Time Off"),
            "type": "ir.actions.act_window",
            "res_model": "hr.leave.refuse.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "active_model": "hr.leave",
                "active_ids": self.ids,
                "default_leave_ids": self.ids,
            },
        }


class HrLeaveRefuseWizard(models.TransientModel):
    _name = "hr.leave.refuse.wizard"
    _description = "Refuse Time Off Wizard"

    leave_ids = fields.Many2many(
        "hr.leave",
        string="Leaves",
        help="Selected time off requests to refuse.",
        readonly=True,
    )
    reason = fields.Text(
        string="Reason",
        required=True,
        help="Explain why this time off request is refused."
    )
    notify_employee = fields.Boolean(
        string="Notify Employee",
        default=True,
        help="Post the reason to the request's chatter so the employee is notified."
    )

    def action_refuse(self):
        self.ensure_one()
        leaves = self.leave_ids.sudo()
        # Post a note (and store reason on the record) before changing the state.
        body = self.reason
        if self.notify_employee:
            for leave in leaves:
                leave.message_post(body=body, subtype_xmlid="mail.mt_note")
        # Persist the last reason on the leave (visible in form + reporting)
        leaves.write({"refuse_reason": self.reason})
        # Call standard refuse flow (handles state + validations)
        # Supports batch refusal.
        leaves.action_refuse()

        return {"type": "ir.actions.act_window_close"}