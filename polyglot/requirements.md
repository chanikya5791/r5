# ShopLite fulfillment business requirements

## Checkout preview

REQ-101: Shoppers can preview the current availability for multiple basket items and see their delivery notification channels using POST /orders/preview.
BR-101: POST /orders/preview reads current stock and never reserves it.

Feature: Multi-item fulfillment preview
Scenario: REQ-101 shows two product availability entries
Given a shopper with email and SMS preferences
When the shopper submits two products to POST /orders/preview
Then HTTP 200 includes both products and both channels

## Fulfillment

REQ-102: Shoppers can place a basket using POST /orders and read its fulfillment status using GET /orders/{id}.
BR-102: PUT /reservations/{orderId} subtracts inventory only once per order.

Feature: Asynchronous order fulfillment
Scenario: REQ-102 fulfills an order and reserves inventory once
Given sufficient inventory for the order
When the shopper submits the basket to POST /orders
Then HTTP 201 confirms acceptance
And GET /orders/{id} eventually reports FULFILLED

## Preferences

REQ-103: Shoppers can replace their notification channels using PUT /profiles/{id} and clear them using DELETE /profiles/{id}.

Feature: Delivery preferences
Scenario: REQ-103 clears delivery preferences
Given a shopper with two saved notification channels
When the shopper calls DELETE /profiles/{id}
Then HTTP 204 confirms removal
And GET /profiles/{id} returns an empty channels array
