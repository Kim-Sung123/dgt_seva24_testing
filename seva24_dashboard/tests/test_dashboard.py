from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSevaDashboard(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env['res.partner'].create({'name': 'Dashboard Customer'})
        cls.vendor = cls.env['res.partner'].create(
            {'name': 'Dashboard Vendor', 'is_seva_vendor': True})
        cls.technician = cls.env['res.users'].create(
            {'name': 'Dashboard Technician', 'login': 'seva24_dash_tech@example.com'})
        cls.service = cls.env['product.product'].create({
            'name': 'Clean Air Conditioner (test)',
            'type': 'service',
            'list_price': 15.0,
            'taxes_id': [(5, 0, 0)],
        })

    def _booking(self):
        return self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'is_booking': True,
            'scheduled_datetime': fields.Datetime.now(),
            'order_line': [(0, 0, {
                'product_id': self.service.id,
                'product_uom_qty': 2,
                'price_unit': 15.0,
            })],
        })

    def _run_to_completed(self, booking):
        booking.action_booking_confirm()
        booking.vendor_id = self.vendor
        booking.action_assign_vendor()
        booking.technician_ids = self.technician
        booking.action_assign_technicians()
        booking.action_start_work()
        booking.action_complete_work()

    def test_open_booking_has_no_gmv(self):
        booking = self._booking()
        self.assertEqual(booking.booking_count, 1)
        self.assertEqual(booking.booking_gmv, 0.0)
        self.assertEqual(booking.commission_amount, 0.0)
        self.assertEqual(booking.completed_count, 0)

    def test_completed_booking_gmv_and_commission(self):
        booking = self._booking()
        self._run_to_completed(booking)
        self.assertEqual(booking.booking_gmv, 30.0)
        self.assertEqual(booking.commission_amount, 3.0)
        self.assertEqual(booking.vendor_amount, 27.0)
        self.assertEqual(booking.completed_count, 1)

    def test_cancelled_booking_has_no_gmv(self):
        booking = self._booking()
        booking.cancel_reason = 'Change of plan'
        booking.action_cancel_booking()
        self.assertEqual(booking.booking_gmv, 0.0)
        self.assertEqual(booking.completed_count, 0)

    def test_line_category_copy(self):
        booking = self._booking()
        line = booking.order_line[0]
        self.assertTrue(line.seva_is_booking)
        self.assertEqual(line.seva_categ_id, self.service.categ_id)
