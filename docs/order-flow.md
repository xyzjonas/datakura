# Order flow (in and out)

Concise map of how a regular order moves through the system. Code in `apps/warehouse/core/services/`, states in `apps/warehouse/models/{orders,warehouse}.py`. Older Czech fragments: [Prijem.md](Prijem.md), [Objednavka.md](Objednavka.md).

User-facing help (`/help`) is typed content in `frontend/src/constants/help/`. Update it when a flow or setting changes.

## Glossary

| Cs term | Code | Model |
|---|---|---|
| objednávka vydaná (to supplier) | OV | `InboundOrder` |
| objednávka přijatá (from customer) | OP | `OutboundOrder` |
| příjemka | P (ZP manufacturing, PV customer return) | `InboundWarehouseOrder` |
| výdejka | V (ZV manufacturing) | `OutboundWarehouseOrder` |
| nabídka | calculation | `OutboundCalculation` |
| dobropis | credit note | `CreditNoteToSupplier` / `CreditNoteToCustomer` |
| dodací list | delivery note | document template (`DocumentTarget.DELIVERY_NOTE`) |

## Inbound (goods in)

| # | Actor | Action | State change | Owner |
|---|---|---|---|---|
| 1 | Warehouse manager | Create OV with items | OV `DRAFT` | `OrdersService.update_or_create_incoming` |
| 2 | Manager | Confirm (needs ≥1 item, certification where required) | OV `DRAFT`→`SUBMITTED` | `OrdersService.transition_order` |
| 3 | Manager | Attach supplier invoice, create P | OV `SUBMITTED`→`RECEIVING`; P `IN_TRANSIT` | `WarehouseService.create_inbound_order`, `OrdersService.store_invoice` |
| 4 | Worker | Goods arrive, pick receiving location | P `IN_TRANSIT`→`DRAFT` | `WarehouseService.confirm_arrival` |
| 5 | Worker | Check goods. Damaged/missing go to a supplier credit note | none (credit note `WAITING`, DP) | `remove_from_order_to_credit_note` |
| 5b | Worker | Optional: split part into child P for fast partial processing | child P `DRAFT` | `offload_items_to_child_order` |
| 6 | Worker | Set tracking per row (serial / package / batch / fungible) | none | `setup_tracking_for_inbound_order_item`, `dissolve_inbound_order_item` |
| 7 | Worker | Confirm: `WarehouseItem`s are materialised, movements written, labels printed | P `DRAFT`→`PENDING`; OV `RECEIVING`→`PUTAWAY` (credit notes are not touched) | `WarehouseService.confirm_draft` |
| 8 | Worker | Put items away from the receiving location | P `PENDING`→`STARTED` while items remain in a putaway location | `WarehouseService.putaway_item` |
| 9 | System | Nothing left in a putaway location | P `COMPLETED`; OV `COMPLETED` once all its P are `COMPLETED` | `_complete_inbound_warehouse_order` |

Notes:
- If everything was offloaded to a child P, the parent completes right after confirm (`complete_inbound_order_if_empty`).
- Creating a P (also ZP, PV; not child P) auto-prints it on the user's default document printer after commit if `GlobalSettings.auto_print_goods_receipt` is on or the request says `print: true`. Never blocks: failures return `print_warning` (`AutoPrintService.print_goods_receipt_on_commit`).
- Manufacturing receipts (ZP) and customer return receipts (PV) have no OV, so no OV transition happens.
- Manufacturing receipts (ZP) are value-neutral by default (unit price = frozen input cost / `out_amount`). `ManufacturingOrderItem.out_unit_price` (>= 0, 0 valid) overrides the ZP unit price; the item then exposes `profit = out_unit_price * out_amount - input cost` (picked `price_at_shipment`, estimated by `in_amount * purchase_price` before picking). Editable only while the order is editable.
- External manufacturing orders (`is_external`): each row has a contractor surcharge `ManufacturingOrderItem.added_price` (total per row in CZK, 0 valid, null = not set; always null / rejected on internal orders). ZP unit price = (frozen input cost + `added_price`) / `out_amount` unless `out_unit_price` overrides it. `PUT /manufacturing-orders/{code}/items/{id}/price` sets it while no ZP of the order is past DRAFT (`price_editable`). ZP `confirm_draft` is blocked (`prices_missing`) while any row is unpriced; the unit price is recomputed there from `InboundWarehouseOrderItem.source_manufacturing_item` (copied on splits / child orders). Order `total_price` = total receipt value - total issue value (compare with the contractor invoice).

### State enums

- `InboundOrderState`: `DRAFT`, `SUBMITTED`, `RECEIVING`, `PUTAWAY`, `COMPLETED`, `CANCELLED`
- `InboundWarehouseOrderState`: `IN_TRANSIT`, `DRAFT`, `PENDING`, `STARTED`, `COMPLETED`, `CANCELLED`

### Cancel / rollback

- OV `cancel`: refused when any P (`PENDING`/`STARTED`/`COMPLETED`) has materialised items. Use a credit note instead.
- OV `rollback`: only `PUTAWAY`→`RECEIVING`.

## Outbound (goods out)

| # | Actor | Action | State change | Owner |
|---|---|---|---|---|
| 1 | Sales (optional) | Quote with a calculation, edit freely | calculation `OPEN`⇄`CLOSED` | `OutboundCalculationsService.transition` |
| 2 | Sales | Create OP (from calculation or directly) | OP `SUBMITTED` | `OutboundCalculationsService.create_order`, `OutboundOrdersService.update_or_create_outgoing` |
| 3 | Sales | Confirm (needs ≥1 item, origin country and customer product codes where required). V with items is created for physical items, each row planned against free stock (picking itinerary), issue note auto-printed | OP `SUBMITTED`→`PICKING`; V created | `OutboundOrdersService.transition_order`, `WarehouseOrderKind.SALES_OUTBOUND` |
| 4 | Worker | Pick by barcode scan - the suggested item. Partial picks and child V possible | V `PENDING`→`STARTED`→`COMPLETED`, derived from picked rows | `WarehouseService.assign_outbound_item`, `_sync_outbound_warehouse_order_state` |
| 5 | System | All V completed | OP →`SENT` (or the invoiced state if an invoice is already attached) | `sync_state_after_warehouse_completion` |
| 6 | Accounting | Invoice one or many OP (needs completed V) | OP `SENT`→`INVOICED`, or `WAITING_FOR_PAYMENT` if the due date has passed | `InvoicesService.create_outbound_invoice`, `sync_state_from_invoice` |
| 7 | Accounting | Mark invoice paid | OP →`COMPLETED_PAID` | `InvoicesService.mark_invoice_paid` |

Notes:
- OP with only non-physical items gets no V and counts as ready for invoicing.
- `WAITING_FOR_PAYMENT` is resolved only when an invoice is created, updated or paid. There is no scheduled job, so it does not flip on its own when the due date passes.
- `PACKING`, `SHIPPING` and `COMPLETED` still exist in the enum. `next` from `PICKING`/`PACKING`/`SHIPPING` goes to `SENT`. Nothing sets `PACKING`/`SHIPPING` in the normal flow.
- When the last row of an open V is removed from the OP (item deleted or amount set to 0), the V is `CANCELLED` (audited). If only picked rows remain it becomes `COMPLETED`. If that leaves only `COMPLETED` V (at least one), the OP is synced to `SENT` (or the invoiced state if already invoiced) so it no longer stays in `PICKING`; otherwise the OP state is unchanged. `CANCELLED` V are ignored when checking whether an OP is ready for invoicing.
- Delivery note and delivery labels are documents/labels printed from templates, they carry no state.

### Picking itinerary (reservations)

- V creation plans every OP row via `picking_planner` (`OutboundOrdersService._plan_rows`): hard requirements (product, package, batch) → goods without batch → opened/partial before sealed → smaller stock first → FIFO → location code. The planner only plans: `OutboundWarehouseOrderItem.reserved_item` + `reserved_amount`; split/unpack still happens at pick time. One V row per proposal.
- Not enough stock: V is still created, the missing amount is a row flagged `unavailable` (red, no reservation). OP confirm is never blocked.
- A reservation blocks only other V rows (`WarehouseItem.reserved_amount` / `free_amount`); `available` / `physical_stock` are untouched. Many rows can share one item (partial reservation).
- Pick (`assign_outbound_item`): scan must be the suggested item or an interchangeable one (`is_interchangeable`: same product, tracking level, package type and batch - none only matches none; location is irrelevant) with enough stock not reserved by other rows for the row's reserved amount. The reservation then moves to the scanned item. Blank (revoked / unavailable) rows accept any item with free stock; an item smaller than the row gives a partial pick (default amount = min(row, free stock)) and the remainder row stays open.
- Released when the V is cancelled (also via OP cancel), the OP row is removed/zeroed or re-planned after an edit, or the row is picked. Offload to a child V moves the reservation with the amount.
- Undo pick: `POST /orders-outgoing/{code}/order-items/{id}/unassign` (`WarehouseService.unassign_outbound_item`, any user, audited). Only for picked rows while V is `PENDING`/`STARTED` and the OP is `PICKING`. The item returns to the location of its pick movement (first putaway location if that is gone, response flag `location_fallback`), the row is open again without reservation. Split items are not merged back. Quick sell: the row is removed from V and OP, the V stays open. The last pick of a regular V completes it, so it cannot be undone.
- `POST /orders-outgoing/{code}/reoptimize` re-plans all unpicked rows. `POST .../order-items/{id}/revoke-reservation` is superuser only and audited. "Print all labels" is a UI loop over the per-row label printing.
- Manufacturing V (ZV) rows are not planned (they only respect reservations of sales V).

### Quick sell (rychlý prodej)

Walk-in customer takes the goods right away. `OutboundOrder.is_quick` marks the OP (badge "Rychlý prodej" in lists/details, also on its V).

- Start: `POST /orders-outgoing/quick` (`customer_code`; scanner: scan the customer code or button on the customer) creates the OP, confirms it (`PICKING`) and opens an empty V in ONE transaction. No confirmation sent, no issue note printed (`OutboundOrdersService.create_quick_order`).
- Add items: ordinary `POST /orders-outgoing/{code}/items`, or from the scanner V: scan a warehouse item, `POST /warehouse/orders-outgoing/{V}/quick/add-and-pick` (OP row + V row planned exactly on that item + pick, one transaction, `WarehouseService.add_and_pick_item`).
- Availability: a quick OP REJECTS items the free stock cannot cover (`QuickSellError`, Czech, 400). Free = in stock and not reserved by other V rows, other orders keep priority. Non-physical products are exempt. Regular orders still create `unavailable` rows.
- A quick V never completes on picking (stays `STARTED`/`PENDING`). `POST /orders-outgoing/{code}/quick/close` ("Uzavřít") completes the V (OP → `SENT`); an empty quick sale is cancelled instead. Refused while rows are unpicked or when already closed. Items cannot be added to a closed quick order.
- Shipping type: on creation it is set to the first (by name) `ShippingType` with `is_personal_pickup` (overrides the customer default; none configured = untouched), audited on the OP.
- Delivery note: closing a non-empty quick sell mails the delivery note automatically, no prompt (`GateEmailService.auto_send`, gate `delivery_note`, default template/account, after commit). No recipient or no SMTP account = skipped; a failure never undoes the close. Sent / skipped / failed is audited on the OP and the V. The UI pops no dialog for quick sells, the manual button stays.
- Invoicing is the regular flow after closing. There is no cleanup of forgotten open quick sales.

### State enums

- `OutboundCalculationState`: `OPEN`, `CLOSED`
- `OutboundOrderState`: `SUBMITTED`, `PICKING`, `PACKING`, `SHIPPING`, `COMPLETED`, `CANCELLED`, `SENT`, `INVOICED`, `WAITING_FOR_PAYMENT`, `COMPLETED_PAID`
- `OutboundWarehouseOrderState`: `DRAFT`, `PENDING`, `STARTED`, `COMPLETED`, `CANCELLED`

### Cancel

- OP `cancel` is allowed while it is still editable (`_assert_order_editable`) **and** no live (non-cancelled) V has a picked row (`warehouse_item` set, not `returned_at`). Otherwise `OutboundOrderHasPickedItemsError` (HTTP 400, `WAR_0013`) and nothing changes - goods left the building, use the return flow instead.
- Allowed cancel (no items, or only unpicked/reserved V) cancels all V in one transaction (`_cancel_warehouse_orders`); both the `cancel` action and `target_state=CANCELLED` go through it.

## Returns (customer sends goods back)

- `OrderReturnsService.create_return` works on OP in `SENT`/`COMPLETED`/`INVOICED`/`WAITING_FOR_PAYMENT`/`COMPLETED_PAID`. Amounts are capped per row (`returnable_amount`).
- Creates PV (`RETURN_INBOUND`, `DRAFT`). A customer credit note (DV, `CreditNoteState.WAITING`) is created **only if the OP has an invoice** (`invoice_id` set, any state). Return before invoicing = rows + PV only; the returned rows net the OP total, so a later invoice is already correct.
- Worker scans returned items (`match_returned_item`, `claim_returned_item`, `receive_returned_item`).
- A returned item (`returned_at` set on its V row) is in stock again and can be picked again: `OutboundWarehouseOrderItem.warehouse_item` is a FK, old rows stay as history; a conditional unique constraint allows only ONE live (not returned) row per item. Ship/return can cycle repeatedly.
- Credit notes are tax documents detached from the warehouse: PV `confirm_draft` does not confirm them, nor does confirming/rejecting a note change any warehouse document.
- `CreditNoteState`: `WAITING` (`waiting_for_confirmation`) → `CONFIRMED` (sets `confirmed_date`) / `REJECTED`. Both note models are N:1 to their order; codes `DV` (issued) / `DP` (received). Notes are editable in every state (audited).

## Expedition date (OP)

- `OutboundOrder.planned_expedition_date` (stored for SQL sorting) = Prague-local `requested_delivery_date` minus N Czech working days (`working_days.py`, `holidays.CZ`). N = `ShippingType.delivery_days`, else `GlobalSettings.default_delivery_days`. Kept in sync by `ExpeditionDateService` (pre_save of the order, post_save of its shipping, bulk recompute of open orders when the days settings change).
- API `expedition_date`: planned date; once `fulfilled_date` is set the actual (local) fulfilment date with `expedition_date_actual = true`; `null` when cancelled / no delivery date.

## Codes

- Top-level docs: `{prefix}{YYYY}{MM}{NNNN}` (monthly, e.g. `OP2026110003`) or `{prefix}{YYYY}{NNNNN}` (yearly), set by the global `code_sequence` setting (`code_sequence.py`).
- Warehouse orders derive from the parent: numeric part of the parent code plus a 3-digit sequence, e.g. `OP2026110003` → `V2026110003001`, `…002` (`generate_linked_code`). Children share the parent's sequence.
- Prefixes: `P`, `ZP`, `PV`, `V`, `ZV` (`warehouse_order_factory.py`).

## Planned (not implemented)

- ABRA export of invoices.
- Automatic payment monitoring (payment is marked manually).
