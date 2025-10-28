{
    "name": "Holiday Extension",
    "version": "1.0",
    "depends": ["hr_holidays", "unified_dep_ext"],
    "category": "Human Resources",
    "description": "add Functions to time off module",
    "data": [
        "security/ir.model.access.csv",
        "security/hr_holiday_ext_security.xml",
        "views/hr_leave_report_ext.xml",
        "views/hr_leave_type_ext.xml",
        "views/resource_calendar_views.xml",
        "views/hr_leave_view_form_manager_ext.xml",
        "views/hr_employee_view_ext.xml",
        "views/control_menu_item.xml",
        "wizard/hr_leave_refuse_wizard_views.xml",
    ],
    "installable": True,
}
