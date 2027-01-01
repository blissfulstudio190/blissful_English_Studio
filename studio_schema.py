import time

import studio_accounting as accounting
import studio_cash_receipts as cash_receipts
import studio_order_numbers as order_numbers
import studio_pro
import studio_request_context as context
from studio_friends import schema as friends_schema
import studio_schema_events as schema_events
import studio_schema_members as schema_members
import studio_schema_orders as schema_orders
from studio_documents import reader_library_prune
from studio_schedule import init_schedule
from studio_time_blocks import init_time_blocks


def init_schema(database):
    with context.db(database) as c:
        accounting.init(c)
        studio_pro.init(c)
        cash_receipts.init(c)
        schema_members.core_tables(c)
        schema_members.booking_locations(c)
        init_time_blocks(c)
        init_schedule(c)
        schema_members.member_profile(c)
        friends_schema(c)
        schema_members.member_notifications(c)
        schema_members.member_tokens(c)
        schema_orders.pass_orders(c, order_numbers.new_order_display_number)
        stamp = time.time()
        studio_pro.preserve_existing_passes(c, stamp)
        reader_library_prune(c, stamp)
        schema_orders.payment_receipts(c)
        schema_events.operations_and_trial(c)
        schema_events.community(c)
        schema_events.booking_events(c)
        schema_events.teacher_notifications(c)
        schema_events.booking_audit(c)
        schema_events.content_notifications(c)
