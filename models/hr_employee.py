from odoo import models, fields, api
import math
from datetime import date


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    leave_ids = fields.One2many("hr.leave", "employee_id", string="Leaves")

    leave_in_window_ids = fields.One2many(
        "hr.leave",
        "employee_id",
        string="Leaves in Window",
        compute="_compute_leave_in_window_ids",
    )

    consumed_rolling_leave_days = fields.Integer(
        string="Consumed Rolling Leave Days",
        compute="get_consumed_rolling_leave_days",
        store=False,
        default=0,
    )

    def getLeavePaidDays(self, calc_start_date, calc_end_date):
        paid_leaves_days = 0
        paid_leaves = self.leave_ids.filtered(
            lambda leave: leave.state == "validate"
            and leave.paid_leave is True
            and leave.holiday_status_id.is_annual_leave is True
            and leave.request_date_from <= calc_end_date
            and leave.request_date_to >= calc_start_date
        )
        for paid_leave in paid_leaves:
            day = paid_leave.number_of_days_display
            paid_leaves_days += day
        return paid_leaves_days

    def _compute_leave_in_window_ids(self):
        for employee in self:
            start_date = date.today()
            end_date = date(start_date.year - 1, start_date.month, start_date.day)
            employee.leave_in_window_ids = employee.leave_ids.filtered(
                lambda leave, start_date=start_date, end_date=end_date: leave.request_date_from
                <= start_date
                and leave.request_date_to >= end_date
            )

    def get_consumed_rolling_leave_days(self):
        start_date = date.today()
        end_date = date(start_date.year - 1, start_date.month, start_date.day)
        total_days = 0
        for leave in self.leave_in_window_ids:
            overlap_start = max(leave.request_date_from, end_date)
            overlap_end = min(leave.request_date_to, start_date)

            if overlap_start <= overlap_end:
                delta = overlap_end - overlap_start
                total_days += delta.days + 1
        self.consumed_rolling_leave_days = total_days
        return total_days

    # Action to show get_reamining_rolling_leave_days
    def action_show_consumed_rolling_leave_days(self):
        self.ensure_one()
        remaining_days = self.get_consumed_rolling_leave_days()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Consumed Rolling Leave Days",
                "message": f"The employee {self.name} has consumed {remaining_days} leave days.",
                "sticky": False,
            },
        }
