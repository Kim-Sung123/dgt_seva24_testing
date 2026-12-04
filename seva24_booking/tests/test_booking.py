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
        cls.service = cls.env['product.product'].create(
            {'name': 'Test Service', 'type': 'service', 'list_price': 10.0})

    def _booking(self, days_ahead=3):
        return self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'is_booking': True,
            'scheduled_datetime': fields.Datetime.now() + timedelta(days=days_ahead),
            'order_line': [(0, 0, {'product_id': self.service.id, 'product_uom_qty': 1})],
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

    def test_cannot_confirm_without_service(self):
        empty = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'is_booking': True,
            'scheduled_datetime': fields.Datetime.now() + timedelta(days=3),
        })
        with self.assertRaises(UserError):
            empty.action_booking_confirm()
        self.assertEqual(empty.booking_state, 'booked')

    def test_cannot_confirm_without_date(self):
        no_date = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'is_booking': True,
            'order_line': [(0, 0, {'product_id': self.service.id, 'product_uom_qty': 1})],
        })
        with self.assertRaises(UserError):
            no_date.action_booking_confirm()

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


@tagged('post_install', '-at_install')
class TestSevaAutoAssign(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env['res.partner'].create({'name': 'Auto Customer'})
        Partner = cls.env['res.partner']
        cls.vendor_a = Partner.create({'name': 'Vendor A', 'is_seva_vendor': True, 'vendor_code': 'AAA'})
        cls.vendor_b = Partner.create({'name': 'Vendor B', 'is_seva_vendor': True, 'vendor_code': 'BBB'})
        users = cls.env['res.users']
        users.create({'name': 'Tech A', 'login': 'tech_a@example.com',
                      'seva_vendor_id': cls.vendor_a.id})
        users.create({'name': 'Tech B', 'login': 'tech_b@example.com',
                      'seva_vendor_id': cls.vendor_b.id})
        cls.service = cls.env['product.product'].create(
            {'name': 'Auto Service', 'type': 'service', 'list_price': 10.0})
        cls.setting = cls.env['seva24.auto.assign.setting']._get()
        cls.setting.enabled = True
        Rule = cls.env['seva24.auto.assign.vendor']
        cls.rule_a = Rule.create({'vendor_id': cls.vendor_a.id, 'priority_rank': 1, 'capacity': 1})
        cls.rule_b = Rule.create({'vendor_id': cls.vendor_b.id, 'priority_rank': 2, 'capacity': 5})

    def _confirmed_booking(self):
        booking = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'is_booking': True,
            'scheduled_datetime': fields.Datetime.now() + timedelta(days=2),
            'order_line': [(0, 0, {'product_id': self.service.id, 'product_uom_qty': 1})],
        })
        booking.action_booking_confirm()
        return booking

    def test_first_priority_vendor_gets_booking(self):
        booking = self._confirmed_booking()
        self.assertEqual(booking.vendor_id, self.vendor_a)
        self.assertEqual(booking.booking_state, 'vendor_assigned')

    def test_capacity_moves_to_next_vendor(self):
        first = self._confirmed_booking()
        second = self._confirmed_booking()
        self.assertEqual(first.vendor_id, self.vendor_a)
        self.assertEqual(second.vendor_id, self.vendor_b)  # vendor A is full (capacity 1)

    def test_no_vendor_leaves_booking_confirmed(self):
        self.setting.enabled = False
        booking = self._confirmed_booking()
        self.assertFalse(booking.vendor_id)
        self.assertEqual(booking.booking_state, 'confirmed')

    def test_vendor_without_technician_is_skipped(self):
        self.vendor_a.technician_ids.unlink()
        booking = self._confirmed_booking()
        self.assertEqual(booking.vendor_id, self.vendor_b)

    def test_vendor_staff_assigns_technician(self):
        staff = self.env['res.users'].create({
            'name': 'Vendor B Staff', 'login': 'staff_b@example.com',
            'seva_staff_vendor_id': self.vendor_b.id})
        self.assertTrue(staff.has_group('seva24_booking.group_seva24_vendor'))
        booking = self._confirmed_booking()
        booking.write({'vendor_id': self.vendor_b.id, 'booking_state': 'vendor_assigned'})
        booking.technician_ids = self.vendor_b.technician_ids
        booking.with_user(staff).action_assign_technicians()
        self.assertEqual(booking.booking_state, 'technician_assigned')
        self.assertEqual(len(booking.job_card_ids), 1)

    def test_round_robin_rotates_vendors(self):
        self.rule_a.capacity = 0
        self.rule_b.capacity = 0
        vendors = [self._confirmed_booking().vendor_id for _i in range(4)]
        self.assertEqual(vendors, [self.vendor_a, self.vendor_b, self.vendor_a, self.vendor_b])

    def test_priority_mode_keeps_first_vendor(self):
        self.setting.assignment_mode = 'priority'
        self.rule_a.capacity = 0
        vendors = [self._confirmed_booking().vendor_id for _i in range(3)]
        self.assertEqual(vendors, [self.vendor_a] * 3)


@tagged('post_install', '-at_install')
class TestSevaBilling(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env['res.partner'].create({'name': 'Billing Customer'})
        cls.service = cls.env['product.product'].create(
            {'name': 'Billing Service', 'type': 'service', 'list_price': 12.0})

    def _booking(self):
        return self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'is_booking': True,
            'scheduled_datetime': fields.Datetime.now() + timedelta(days=3),
            'order_line': [(0, 0, {'product_id': self.service.id, 'product_uom_qty': 1})],
        })

    def test_quotation_number_and_status(self):
        booking = self._booking()
        self.assertRegex(booking.quotation_ref, r'^QT/GEN/\d{4}/\d{6}$')
        self.assertNotEqual(booking.quotation_ref, booking.booking_ref)
        self.assertEqual(booking.quotation_state, 'draft')
        booking.action_issue_quotation()
        self.assertEqual(booking.quotation_state, 'issued')
        with self.assertRaises(UserError):
            booking.action_issue_quotation()

    def test_cancel_cancels_quotation(self):
        booking = self._booking()
        booking.cancel_reason = 'Customer changed mind'
        booking.action_cancel_booking()
        self.assertEqual(booking.quotation_state, 'cancelled')

    def test_go_to_booking(self):
        booking = self._booking()
        action = booking.action_open_booking()
        self.assertEqual(action['res_id'], booking.id)
        self.assertEqual(action['res_model'], 'sale.order')

    def test_backfill_old_booking(self):
        booking = self._booking()
        booking.quotation_ref = False
        self.env['sale.order']._backfill_quotation_refs()
        self.assertTrue(booking.quotation_ref)

    def test_invoice_made_when_completed(self):
        booking = self._booking()
        booking.write({'booking_state': 'in_progress'})
        booking._booking_move(('in_progress',), 'completed')
        invoices = booking.invoice_ids
        if invoices:
            self.assertEqual(invoices.state, 'posted')
        else:
            # No accounting setup in this database: the reason is in the history.
            self.assertIn('Invoice was not created', ' '.join(booking.history_ids.mapped('note')))
