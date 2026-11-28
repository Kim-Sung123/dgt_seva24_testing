# Seva24 on Odoo 19

Custom addons that rebuild the Seva24 booking workflow in Odoo 19 Enterprise.

- `seva24_booking`: booking detail screen, 10 statuses, job cards, reschedule/cancel, quotation PDF, roles, vendor technicians
- `seva24_dashboard`: GMV, commission, vendor leaderboard, staff performance, popular services (depends on `seva24_booking`)

## Install
Copy both folders into your `custom` addons folder, then:

    python odoo-bin -c odoo.conf -d YOUR_DB --addons-path="addons,odoo/addons,custom" -i seva24_booking,seva24_dashboard --stop-after-init

Use `-u` instead of `-i` to upgrade after changes.
