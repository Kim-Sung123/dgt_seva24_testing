{
    'name': 'Seva24 Booking',
    'version': '19.0.2.1.0',
    'category': 'Sales',
    'summary': 'Seva24 booking workflow: booking detail screen, 9-step status bar, '
               'job cards, reschedule/cancel, quotation PDF, roles',
    'author': 'Seva24 team',
    'license': 'LGPL-3',
    'depends': ['sale', 'mail'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/sequence.xml',
        'report/quotation_report.xml',
        'views/sale_order_views.xml',
        'views/job_card_views.xml',
        'views/wizard_views.xml',
        'views/category_views.xml',
        'views/res_partner_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': True,
}
