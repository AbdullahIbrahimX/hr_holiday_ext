from odoo import models, fields, api
from calendar import monthrange
from datetime import date


class HRLeaveReportExt(models.Model):
    _inherit = "hr.leave.type"

    max_days_at_year = fields.Integer(
        string="Max. Days annually",
        help="Specify the total number of time-off days allowed annually.",
        default=0,
    )
    claimed_after_days = fields.Integer(
        string="Days to qualify",
        help="Specify the number of days an employee must be employed to qualify for this time off.",
        default=0,
    )
    max_days_at_once = fields.Integer(
        string="Max. Days in request",
        help="Specify the limit of time-off days that can be taken at one time",
        default=0,
    )
    allowed_times = fields.Integer(
        string="Allowed times",
        help="Specify how many times employees are allowed to use this time off",
        default=0,
    )
    is_annual_leave = fields.Boolean(string="Is Annual Leave", default=False)
