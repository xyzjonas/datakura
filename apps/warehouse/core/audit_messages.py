from dataclasses import dataclass
from enum import Enum


class AuditLanguage(str, Enum):
    EN = "EN"
    CS = "CS"


@dataclass(frozen=True)
class LocalizedAuditMessage:
    translations: dict[AuditLanguage, str]

    @property
    def EN(self) -> str:
        return self.translations[AuditLanguage.EN]

    @property
    def CS(self) -> str:
        return self.translations[AuditLanguage.CS]

    def by_language(self, language: AuditLanguage) -> str:
        return self.translations[language]


class AuditMessages:
    NEW_INBOUND_ORDER_CREATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "New inbound order created",
            AuditLanguage.CS: "Nová příchozí objednávka byla vytvořena",
        }
    )
    WAREHOUSE_ORDER_UPDATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Warehouse order updated",
            AuditLanguage.CS: "Skladová objednávka byla aktualizována",
        }
    )
    INBOUND_ORDER_STATE_CHANGED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Inbound order state changed from '{old_state}' to '{new_state}'",
            AuditLanguage.CS: "Stav příchozí objednávky se změnil z '{old_state}' na '{new_state}'",
        }
    )
    OUTBOUND_ORDER_STATE_CHANGED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Outbound order state changed from '{old_state}' to '{new_state}'",
            AuditLanguage.CS: "Stav vydané objednávky se změnil z '{old_state}' na '{new_state}'",
        }
    )
    CREDIT_NOTE_STATE_CHANGED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Credit note state changed from '{old_state}' to '{new_state}'",
            AuditLanguage.CS: "Stav dobropisu se změnil z '{old_state}' na '{new_state}'",
        }
    )
    CREDIT_NOTE_UPDATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Credit note updated",
            AuditLanguage.CS: "Dobropis byl upraven",
        }
    )
    CREDIT_NOTE_ITEMS_EDITED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Credit note items edited",
            AuditLanguage.CS: "Položky dobropisu byly upraveny",
        }
    )
    CREDIT_NOTE_ITEM_ADDED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Item added to the credit note",
            AuditLanguage.CS: "Položka byla přidána do dobropisu",
        }
    )
    ITEM_RETURNED_BY_CUSTOMER = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Item received back from the customer with receipt '{receipt_code}'",
            AuditLanguage.CS: "Položka byla přijata zpět od zákazníka příjemkou '{receipt_code}'",
        }
    )
    GOODS_RETURNED_BY_CUSTOMER = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Goods returned by the customer, receipt '{receipt_code}' and credit note '{credit_note_code}' created",
            AuditLanguage.CS: "Zboží bylo vráceno zákazníkem, vytvořena příjemka '{receipt_code}' a dobropis '{credit_note_code}'",
        }
    )
    GOODS_RETURNED_BY_CUSTOMER_NO_CREDIT_NOTE = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Goods returned by the customer, receipt '{receipt_code}' created (order not invoiced, no credit note)",
            AuditLanguage.CS: "Zboží bylo vráceno zákazníkem, vytvořena příjemka '{receipt_code}' (objednávka nebyla fakturována, bez dobropisu)",
        }
    )
    CREDIT_NOTE_CREATED_FOR_OUTBOUND_ORDER = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Credit note '{credit_note_code}' created for returned goods",
            AuditLanguage.CS: "Dobropis '{credit_note_code}' byl vytvořen pro vrácené zboží",
        }
    )
    CREDIT_NOTE_CREATED_FOR_INBOUND_ORDER = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Credit note '{credit_note_code}' created for inbound order",
            AuditLanguage.CS: "Dobropis '{credit_note_code}' byl vytvořen pro příchozí objednávku",
        }
    )
    INVOICE_STORED_FOR_INBOUND_ORDER = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Invoice '{invoice_code}' stored for inbound order",
            AuditLanguage.CS: "Faktura '{invoice_code}' byla uložena pro příchozí objednávku",
        }
    )
    INVOICE_CREATED_FOR_OUTBOUND_ORDER = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Invoice '{invoice_code}' created for outbound order",
            AuditLanguage.CS: "Faktura '{invoice_code}' byla vytvořena pro vydanou objednávku",
        }
    )
    INVOICE_STORED_FOR_OUTBOUND_ORDER = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Invoice '{invoice_code}' stored for outbound order",
            AuditLanguage.CS: "Faktura '{invoice_code}' byla uložena pro vydanou objednávku",
        }
    )
    INVOICE_CREATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Invoice created",
            AuditLanguage.CS: "Faktura byla vytvořena",
        }
    )
    INVOICE_HISTORY_BACKFILLED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Invoice created (history record added retroactively)",
            AuditLanguage.CS: "Faktura byla vytvořena (záznam historie doplněn dodatečně)",
        }
    )
    INVOICE_UPDATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Invoice updated",
            AuditLanguage.CS: "Faktura byla aktualizována",
        }
    )
    INVOICE_ITEMS_EDITED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Invoice items edited manually",
            AuditLanguage.CS: "Položky faktury byly ručně upraveny",
        }
    )
    INVOICE_MARKED_AS_PAID = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Invoice marked as paid",
            AuditLanguage.CS: "Faktura byla označena jako uhrazená",
        }
    )
    ITEM_PARTIALLY_MOVED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Item partially moved",
            AuditLanguage.CS: "Položka byla částečně přesunuta",
        }
    )
    ITEM_CREATED_BY_PARTIAL_MOVE = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Created by partial move of a non-fungible item to a new location",
            AuditLanguage.CS: "Vytvořeno částečným přesunem nezaměnitelné položky na nové umístění",
        }
    )
    PACKAGE_UNPACKED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Package unpacked: {amount_unpacked} units removed, {amount_remaining} remaining",
            AuditLanguage.CS: "Balení rozbaleno: {amount_unpacked} jednotek odebráno, {amount_remaining} zbývá",
        }
    )
    ITEM_CREATED_BY_UNPACKING = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Item created by unpacking from package {original_item_id}",
            AuditLanguage.CS: "Položka vytvořena rozbalením z balení {original_item_id}",
        }
    )
    ORDER_ITEM_SPLIT_FOR_PARTIAL_FULFILLMENT = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Order item split: fulfilled {fulfilled_amount}, remaining {remaining_amount}",
            AuditLanguage.CS: "Položka objednávky rozdělena: splněno {fulfilled_amount}, zbývá {remaining_amount}",
        }
    )
    WAREHOUSE_ORDER_BOUND_TO_PURCHASE_ORDER = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Bound to order '{purchase_order_code}'",
            AuditLanguage.CS: "Svázáno s objednávkou '{purchase_order_code}'",
        }
    )
    ORDER_CODE_REFERENCE = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "{order_code}",
            AuditLanguage.CS: "{order_code}",
        }
    )
    TRACKING_SETUP = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "{order_code}: setting up item tracking -> {tracking_level}",
            AuditLanguage.CS: "{order_code}: nastavení sledování položky -> {tracking_level}",
        }
    )
    WAREHOUSE_ORDER_STATE_CHANGED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Warehouse order state changed from '{old_state}' to '{new_state}'",
            AuditLanguage.CS: "Stav skladové objednávky se změnil z '{old_state}' na '{new_state}'",
        }
    )
    WAREHOUSE_ORDER_CANCELLED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Warehouse order '{warehouse_order_code}' cancelled, assignments released",
            AuditLanguage.CS: "Skladová objednávka '{warehouse_order_code}' zrušena, přiřazení uvolněna",
        }
    )
    CREDIT_NOTE_CREATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Credit note created",
            AuditLanguage.CS: "Dobropis byl vytvořen",
        }
    )
    ITEM_DISCARDED_TO_CREDIT_NOTE = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Item discarded to credit note",
            AuditLanguage.CS: "Položka byla vyřazena do dobropisu",
        }
    )
    AVERAGE_PURCHASE_PRICE_RECALCULATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Average purchase price recalculated",
            AuditLanguage.CS: "Průměrná nákupní cena byla přepočítána",
        }
    )

    ORDER_CREATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Order created",
            AuditLanguage.CS: "Objednávka byla vytvořena",
        }
    )
    ORDER_ATTACHMENT_ADDED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Attachment '{name}' added",
            AuditLanguage.CS: "Příloha '{name}' byla přidána",
        }
    )
    ORDER_ATTACHMENT_DELETED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Attachment '{name}' deleted",
            AuditLanguage.CS: "Příloha '{name}' byla smazána",
        }
    )
    ORDER_UPDATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Order updated",
            AuditLanguage.CS: "Objednávka byla aktualizována",
        }
    )
    ORDER_SHIPPING_UPDATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Shipping information updated",
            AuditLanguage.CS: "Informace o dopravě byly aktualizovány",
        }
    )
    CALCULATION_CREATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Calculation created",
            AuditLanguage.CS: "Nabídka byla vytvořena",
        }
    )
    CALCULATION_UPDATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Calculation updated",
            AuditLanguage.CS: "Nabídka byla aktualizována",
        }
    )
    CALCULATION_STATE_CHANGED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Calculation state changed from '{old_state}' to '{new_state}'",
            AuditLanguage.CS: "Stav nabídky se změnil z '{old_state}' na '{new_state}'",
        }
    )
    CALCULATION_DELETED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Calculation deleted",
            AuditLanguage.CS: "Nabídka byla smazána",
        }
    )
    ORDER_CREATED_FROM_CALCULATION = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Order created from calculation '{calculation_code}'",
            AuditLanguage.CS: "Objednávka byla vytvořena z nabídky '{calculation_code}'",
        }
    )
    CALCULATION_CONVERTED_TO_ORDER = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Order '{order_code}' created from this calculation",
            AuditLanguage.CS: "Z nabídky byla vytvořena objednávka '{order_code}'",
        }
    )
    PRODUCT_CREATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Product created",
            AuditLanguage.CS: "Produkt byl vytvořen",
        }
    )
    PRODUCT_UPDATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Product updated",
            AuditLanguage.CS: "Produkt byl aktualizován",
        }
    )
    PRODUCT_PRICE_CORRECTED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Purchase price changed by the warehouse value correction",
            AuditLanguage.CS: "Nákupní cena změněna korekcí hodnoty skladu",
        }
    )
    MANUAL_CORRECTION = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Manual correction",
            AuditLanguage.CS: "Ruční oprava",
        }
    )
    INITIAL_STOCK_REGISTRATION = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Initial stock registration",
            AuditLanguage.CS: "Počáteční registrace zásob",
        }
    )
    CORRECTED_QUANTITY = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Corrected quantity",
            AuditLanguage.CS: "Opravené množství",
        }
    )
    WAREHOUSE_ORDER_ADJUSTED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Warehouse order adjusted",
            AuditLanguage.CS: "Skladová objednávka byla upravena",
        }
    )
    CHILD_WAREHOUSE_ORDER_CREATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Child warehouse order '{child_code}' created from '{parent_code}'",
            AuditLanguage.CS: "Podřízená příjemka/výdejka '{child_code}' vytvořena z '{parent_code}'",
        }
    )
    ITEM_OFFLOADED_TO_CHILD_ORDER = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Item offloaded (amount={amount}) to child order '{child_code}'",
            AuditLanguage.CS: "Položka přesunuta (množství={amount}) do podřízené objednávky '{child_code}'",
        }
    )
    PICK_RESERVATION_REVOKED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Picking suggestion revoked",
            AuditLanguage.CS: "Návrh vychystání byl zrušen",
        }
    )
    PICK_UNDONE = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Pick undone on order '{order_code}', item returned to '{location}'",
            AuditLanguage.CS: "Vychystání zrušeno na výdejce '{order_code}', položka vrácena na '{location}'",
        }
    )
    PICK_PLAN_REOPTIMIZED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Picking itinerary re-optimized",
            AuditLanguage.CS: "Itinerář vychystání byl přepočítán",
        }
    )
    CUSTOMER_CREATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Customer created",
            AuditLanguage.CS: "Zákazník byl vytvořen",
        }
    )
    CUSTOMER_UPDATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Customer updated",
            AuditLanguage.CS: "Zákazník byl aktualizován",
        }
    )
    CUSTOMER_IMPORTED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Customer imported",
            AuditLanguage.CS: "Zákazník byl naimportován",
        }
    )
    CUSTOMER_UPDATED_BY_IMPORT = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Customer already existed, updated through import",
            AuditLanguage.CS: "Zákazník již existoval, aktualizován importem",
        }
    )
    PRODUCT_IMPORTED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Product imported",
            AuditLanguage.CS: "Produkt byl naimportován",
        }
    )
    PRODUCT_UPDATED_BY_IMPORT = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Product already existed, updated through import",
            AuditLanguage.CS: "Produkt již existoval, aktualizován importem",
        }
    )
    CONTACT_PERSON_CREATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Contact person created",
            AuditLanguage.CS: "Kontaktní osoba byla vytvořena",
        }
    )
    CONTACT_PERSON_UPDATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Contact person updated",
            AuditLanguage.CS: "Kontaktní osoba byla aktualizována",
        }
    )
    CONTACT_PERSON_DELETED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Contact person deleted",
            AuditLanguage.CS: "Kontaktní osoba byla smazána",
        }
    )
    NEW_MANUFACTURING_ORDER_CREATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "New manufacturing order created",
            AuditLanguage.CS: "Nová výrobní zakázka byla vytvořena",
        }
    )
    MANUFACTURING_ORDER_UPDATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Manufacturing order updated",
            AuditLanguage.CS: "Výrobní zakázka byla aktualizována",
        }
    )
    MANUFACTURING_ORDER_OUTBOUND_ORDER_CHANGED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Manufacturing order linked to customer order changed from '{old_code}' to '{new_code}'",
            AuditLanguage.CS: "Odkaz výrobní zakázky na objednávku se změnil z '{old_code}' na '{new_code}'",
        }
    )
    MANUFACTURING_ORDER_STATE_CHANGED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Manufacturing order state changed from '{old_state}' to '{new_state}'",
            AuditLanguage.CS: "Stav výrobní zakázky se změnil z '{old_state}' na '{new_state}'",
        }
    )
    MANUFACTURING_OUTBOUND_ORDER_CREATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Outbound warehouse order '{code}' created for manufacturing",
            AuditLanguage.CS: "Výdejka '{code}' byla vytvořena pro výrobu",
        }
    )
    MANUFACTURING_INBOUND_ORDER_CREATED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Inbound warehouse order '{code}' created for manufacturing return",
            AuditLanguage.CS: "Příjemka '{code}' byla vytvořena pro návrat z výroby",
        }
    )
    MANUFACTURING_INSPECTION_SAVED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Quality inspection table of item #{item} saved ({columns} columns, {rows} rows, {filled}/{total} cells filled)",
            AuditLanguage.CS: "Tabulka kontroly kvality položky č. {item} byla uložena ({columns} sloupců, {rows} řádků, vyplněno {filled}/{total} buněk)",
        }
    )
    MANUFACTURING_INSPECTION_DELETED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Quality inspection table of item #{item} deleted",
            AuditLanguage.CS: "Tabulka kontroly kvality položky č. {item} byla smazána",
        }
    )
    MANUFACTURING_ITEM_PRICE_SET = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Contractor price of item #{item} set to {price} CZK",
            AuditLanguage.CS: "Cena dodavatele položky č. {item} byla nastavena na {price} Kč",
        }
    )
    PRINT_SENT = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Print of '{document}' sent to printer '{printer}'",
            AuditLanguage.CS: "Tisk '{document}' byl odeslán na tiskárnu '{printer}'",
        }
    )
    PRINT_FAILED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Print of '{document}' on printer '{printer}' failed: {error}",
            AuditLanguage.CS: "Tisk '{document}' na tiskárně '{printer}' selhal: {error}",
        }
    )
    AUTO_PRINT_FAILED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Automatic print of '{document}' did not start: {error}",
            AuditLanguage.CS: "Automatický tisk '{document}' se nespustil: {error}",
        }
    )
    PRINT_RETRIED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Print of '{document}' on printer '{printer}' retried (attempt {attempt}): {error}",
            AuditLanguage.CS: "Tisk '{document}' na tiskárně '{printer}' byl opakován (pokus {attempt}): {error}",
        }
    )
    EMAIL_FAILED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Sending of '{document}' by e-mail to {recipients} failed: {error}",
            AuditLanguage.CS: "Odeslání '{document}' e-mailem na {recipients} selhalo: {error}",
        }
    )
    EMAIL_SENT = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Document '{document}' sent by e-mail to {recipients}",
            AuditLanguage.CS: "Dokument '{document}' byl odeslán e-mailem na {recipients}",
        }
    )
    DELIVERY_NOTE_AUTO_QUEUED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Delivery note sent automatically to {recipients}",
            AuditLanguage.CS: "Dodací list odeslán automaticky na {recipients}",
        }
    )
    DELIVERY_NOTE_AUTO_SKIPPED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Delivery note not sent automatically: {reason}",
            AuditLanguage.CS: "Dodací list nebyl automaticky odeslán: {reason}",
        }
    )
    DELIVERY_NOTE_AUTO_FAILED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Automatic delivery note e-mail failed: {error}",
            AuditLanguage.CS: "Automatické odeslání dodacího listu selhalo: {error}",
        }
    )
    ORDER_SHIPPING_TYPE_AUTO = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Shipping type of the quick sell set to '{shipping_type}'",
            AuditLanguage.CS: "Druh dopravy rychlého prodeje nastaven na '{shipping_type}'",
        }
    )
    WAREHOUSE_PURGED = LocalizedAuditMessage(
        {
            AuditLanguage.EN: "Warehouse purged: {items} items, {movements} movements and {batches} batches deleted",
            AuditLanguage.CS: "Sklad byl vyčištěn: smazáno {items} položek, {movements} pohybů a {batches} šarží",
        }
    )
