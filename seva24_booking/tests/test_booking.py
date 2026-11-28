from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSevaBooking(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env['res.partner'].create({'name': 'Test Customer'})
        cls.vendor = cls.env['res.partner'].create(
            {'name': 'Test Vendor', 'is_seva_vendor': True, 'vendor_code': 'TST'})
        cls.technician = cls.env['res.users'].create(
            {'name': 'Test Technician', 'login': 'seva24_tech@example.com'})

    def _booking(self, days_ahead=3):
        return self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'is_booking': True,
            'scheduled_datetime': fields.Datetime.now() + timedelta(days=days_ahead),
        })

    def _to_member_assigned(self, booking):
        booking.action_booking_confirm()
        booking.vendor_id = self.vendor
        booking.action_assign_vendor()
        booking.technician_ids = self.technician
        booking.action_assign_technicians()

    def test_reference_and_history(self):
        booking = self._booking()
        self.assertRegex(booking.booking_ref, r'^SB/GEN/\d{4}/\d{6}$')
        self.assertEqual(booking.booking_state, 'booked')
        self.assertEqual(booking.history_ids.mapped('state'), ['booked'])

    def test_full_flow_with_job_card(self):
        booking = self._booking()
        self._to_member_assigned(booking)
        self.assertEqual(booking.booking_state, 'technician_assigned')
        card = booking.job_card_ids
        self.assertEqual(len(card), 1)
        self.assertRegex(card.name, r'^JC/TST/\d{4}/\d{6}$')
        self.assertEqual(card.state, 'todo')
        card.action_on_the_way()
        self.assertEqual(booking.booking_state, 'on_the_way')
        card.action_arrived()
        self.assertEqual(booking.booking_state, 'arrived')
        card.action_start_job()
        self.assertEqual(booking.booking_state, 'in_progress')
        card.action_complete_job()
        self.assertEqual(booking.booking_state, 'completed')
        self.assertEqual(card.state, 'completed')
        booking.action_mark_paid()
        self.assertEqual(booking.booking_state, 'paid')
        self.assertEqual(
            booking.history_ids.mapped('state'),
            ['booked', 'confirmed', 'vendor_assigned', 'technician_assigned',
             'on_the_way', 'arrived', 'in_progress', 'completed', 'paid'])

    def test_cannot_skip_a_step(self):
        booking = self._booking()
        booking.vendor_id = self.vendor
        with self.assertRaises(UserError):
            booking.action_assign_vendor()  # still 'booked', not 'confirmed'

    def test_vendor_is_required(self):
        booking = self._booking()
        booking.action_booking_confirm()
        with self.assertRaises(UserError):
            booking.action_assign_vendor()

    def test_cancel_needs_reason(self):
        booking = self._booking()
        with self.assertRaises(UserError):
            booking.action_cancel_booking()
        booking.cancel_reason = 'Change of plan'
        booking.action_cancel_booking()
        self.assertEqual(booking.booking_state, 'cancelled')

    def test_cancel_wizard(self):
        booking = self._booking()
        wizard = self.env['seva24.cancel.wizard'].create(
            {'order_id': booking.id, 'reason': 'Not needed'})
        wizard.action_confirm()
        self.assertEqual(booking.booking_state, 'cancelled')

    def test_reschedule_wizard_updates_job_card(self):
        booking = self._booking()
        self._to_member_assigned(booking)
        new_time = fields.Datetime.now() + timedelta(days=7)
        wizard = self.env['seva24.reschedule.wizard'].create(
            {'order_id': booking.id, 'new_datetime': new_time})
        wizard.action_confirm()
        self.assertEqual(booking.scheduled_datetime, new_time)
        self.assertEqual(booking.job_card_ids.scheduled_datetime, new_time)

    def test_no_reschedule_after_work_starts(self):
        booking = self._booking()
        self._to_member_assigned(booking)
        booking.job_card_ids.action_start_job()
        with self.assertRaises(UserError):
            booking.scheduled_datetime = fields.Datetime.now() + timedelta(days=6)

    def test_customer_cancel_needs_24_hours(self):
        soon = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'is_booking': True,
            'scheduled_datetime': fields.Datetime.now() + timedelta(hours=2),
        })
        with self.assertRaises(UserError):
            soon.customer_cancel('Too late')
        later = self._booking(days_ahead=3)
        later.customer_cancel('Change of plan')
        self.assertEqual(later.booking_state, 'cancelled')
