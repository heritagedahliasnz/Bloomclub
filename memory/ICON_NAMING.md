# Bloom Club Icon Naming Convention

When you ZIP up your PNGs, name each file using this pattern so the ZIP importer
auto-categorises and links them to status keys.

## Filename pattern
```
<category>__<status_key>__<display name>.png
```
- Double underscore (`__`) between fields
- `<status_key>` is optional — for plain stickers omit it: `<category>__<display name>.png`
- Spaces, hyphens or underscores inside the display name are all converted to spaces

Or organise inside subfolders matching a category and just name the file:
```
status_lifecycle/grower.active__Active Grower.png
```

## Canonical categories
| Category folder | Used for |
|---|---|
| `status_lifecycle` | grower/application stages, subscriber lifecycle |
| `payments_billing` | deposit, paid in full, payment plan, outstanding |
| `capacity_availability` | capacity full, available, low stock |
| `communications` | messages, announcements, notifications, broadcasts |
| `portal_badges` | VIP, Bloom Club Member, Top Grower, Regional Leader, Founding |
| `portal_navigation` | sticker grid tabs for Grower / Subscriber portals |
| `grower_operations` | harvest submitted, forecast submitted, delivery completed, etc. |
| `console_system` | admin actions, system settings, reports |
| `subscriber_rewards` | first delivery, 12 week member, seasonal, referral, VIP access |
| `community_events` | workshop, training, event, opportunity, grower meeting |
| `utility_core` | home, profile, settings, search, notifications, alerts, etc. |

## Canonical status keys (matched by `<StatusIcon name="…">`)
### Grower lifecycle
- `grower.registered` · `grower.reading` · `grower.ready_to_apply`
- `grower.applicant` · `grower.under_review` · `grower.more_info` · `grower.approved`
- `grower.awaiting_signature` · `grower.onboarding` · `grower.active` · `grower.declined`

### Application admin (matches Console pipeline)
- `application.new` · `application.under_review` · `application.more_info_requested`
- `application.approved` · `application.declined`

### Subscriber lifecycle
- `subscriber.active` · `subscriber.paused` · `subscriber.pending`
- `subscriber.waitlisted` · `subscriber.gift` · `subscriber.completed`

### Delivery
- `delivery.scheduled` · `delivery.packed` · `delivery.out_for_delivery`
- `delivery.delivered` · `delivery.collection_ready` · `delivery.issue`

### Payment
- `payment.deposit_paid` · `payment.payment_plan` · `payment.paid_in_full` · `payment.outstanding`

### Badges
- `badge.vip` · `badge.bloom_club_member` · `badge.top_grower`
- `badge.regional_leader` · `badge.founding_subscriber` · `badge.founding_grower`

### Subscriber rewards
- `reward.first_delivery` · `reward.12_week` · `reward.seasonal`
- `reward.referral` · `reward.vip_access`

### Grower operations
- `op.subscribers_added` · `op.capacity_full` · `op.harvest_submitted`
- `op.forecast_submitted` · `op.delivery_completed` · `op.care_plan_updated`
- `op.notes_submitted` · `op.compliance_complete` · `op.field_maintenance` · `op.photo_submitted`

### Portal navigation (sticker grid tabs)
- Grower portal: `nav.grower.dashboard` · `nav.grower.subscribers` · `nav.grower.allocations` · `nav.grower.delivery_schedule` · `nav.grower.availability` · `nav.grower.stem_forecaster` · `nav.grower.harvest_reports` · `nav.grower.payments` · `nav.grower.messages` · `nav.grower.documents` · `nav.grower.grower_network` · `nav.grower.farm_profile` · `nav.grower.growth_tracker`
- Subscriber portal: `nav.subscriber.dashboard` · `nav.subscriber.my_subscription` · `nav.subscriber.my_deliveries` · `nav.subscriber.my_grower` · `nav.subscriber.billing` · `nav.subscriber.gift_subscriptions` · `nav.subscriber.flower_preferences` · `nav.subscriber.messages` · `nav.subscriber.bulletin_board` · `nav.subscriber.rewards` · `nav.subscriber.my_account`

### Utility (UI everywhere)
- `ui.home` · `ui.profile` · `ui.settings` · `ui.search` · `ui.notifications` · `ui.alerts`
- `ui.messages` · `ui.documents` · `ui.calendar` · `ui.payments` · `ui.subscribers` · `ui.deliveries` · `ui.reports`

## Example file names
```
status_lifecycle__grower.active__Active Grower.png
status_lifecycle__delivery.packed__Packed.png
portal_navigation__nav.grower.dashboard__Dashboard.png
portal_badges__badge.founding_grower__Founding Grower.png
subscriber_rewards__reward.first_delivery__First Delivery.png
utility_core__ui.search__Search.png
```

## ZIP it
Pack them all (you can keep them flat or in subfolders), drop the ZIP into
**Console → Media Library → ZIP Import**, and the system will create every
Media Library entry automatically. They will then render anywhere a
`<StatusIcon name="…" />` is used.
