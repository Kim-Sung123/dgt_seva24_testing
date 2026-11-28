{
    'name': 'Seva24 Dashboard',
    'version': '19.0.1.0.0',
    'category': 'Sales',
    'summary': 'Admin dashboard for Seva24 bookings: GMV, commission, vendors, '
               'staff and popular services',
    'author': 'Seva24 team',
    'license': 'LGPL-3',
    'depends': ['seva24_booking'],
    'data': [
        'views/dashboard_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
}
