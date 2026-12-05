Feature: Booking and maintenance workflows
  Customers can book and cancel their own time slots, while maintenance
  requests make cabins unavailable until an administrator resolves them.

  Scenario: Customer books an available cabin
    Given an authenticated customer
    And an active cabin
    And a future 30-minute slot
    When the customer submits a booking for the selected slot
    Then the API returns status 201
    And the customer's booking list contains the new booking

  Scenario: Customer cannot book an occupied slot
    Given an authenticated customer
    And an active cabin
    And a future 30-minute slot
    And another customer has booked the selected slot
    When the customer submits a booking for the selected slot
    Then the API returns status 409
    And the existing booking is the only booking

  Scenario Outline: API accepts only supported booking durations
    Given an authenticated customer
    And an active cabin
    And a future 30-minute slot
    When the customer submits a booking for <duration> minutes
    Then the API returns status <status>
    And the booking count is <count>

    Examples:
      | duration | status | count |
      | 15       | 201    | 1     |
      | 20       | 400    | 0     |
      | 30       | 201    | 1     |
      | 45       | 201    | 1     |

  Scenario: Customer cancels their own booking
    Given an authenticated customer
    And an active cabin
    And the customer owns a booking
    When the customer cancels the booking
    Then the API returns status 204
    And the booking no longer exists

  Scenario: Customer cannot cancel another customer's booking
    Given an authenticated customer
    And an active cabin
    And another customer owns a booking
    When the customer cancels the booking
    Then the API returns status 404
    And the booking still exists

  Scenario: Open maintenance request removes the cabin from availability
    Given an authenticated customer
    And an active cabin
    When the customer reports a cabin issue
    Then the API returns status 201
    And the cabin is not available for the selected date

  Scenario: Resolving a maintenance request restores cabin availability
    Given an authenticated customer
    And an active cabin
    And the cabin has an open maintenance request
    When an administrator resolves the maintenance request
    Then the maintenance request is resolved
    And the cabin is available for the selected date
