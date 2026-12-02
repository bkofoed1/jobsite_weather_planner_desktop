# App Overview
Build a United States-only jobsite weather planning desktop application in Python using Tkinter and ttk. Users select a jobsite on an interactive map, choose a starting date and work schedule, and receive a seven-day hourly forecast from Open-Meteo. The app evaluates crane lifts, concrete pours, and roofing against the specified weather thresholds, presenting daily Go/Caution/No-Go ratings and workability percentages alongside hourly details. It clearly explains rating reasons, forecast freshness, missing data, and safety limitations. The application runs as a native desktop window; it is not a website or browser-based app.

# Jobsite Weather Planner Desktop App

## Purpose
Click a jobsite on a map and get a 7-day forecast 
showing which days are safe for the work that weather 
can stop: crane lifts, concrete pours, and roofing.

## Inputs
- Starting date that can be typed or chosen from a calendar. Default is current date. Allow dates from the previous 10 local calendar days through the latest date supported by the Open-Meteo forecast endpoint. For past dates, show only forecast data available through that endpoint; do not present it as observed historical weather.
- Location chosen by clicking an interactive OpenStreetMap street map displayed in the Tkinter window. Show map attribution and require an internet connection for map tiles; preserve keyboard pin movement and US-only coordinate bounds.
- Timezone: use the local timezone returned for the selected map coordinates. Display dates and hourly results in that timezone, including daylight-saving-time adjustments. Do not use the user's device timezone.
- Units: use US customary units by default: Fahrenheit (°F), miles per hour (mph), inches (in), and percent (%) for rain probability. The app may optionally show converted metric values, but ratings and calculations must use the same base-unit values consistently.
- Crane parameters: use a hypothetical crane as the default. The displayed limits are planning assumptions, not manufacturer approvals. Sustained wind of 20 mph or less and gusts of 25 mph or less are Go; sustained wind above 20 mph through 25 mph or gusts above 25 mph through 30 mph are Caution; sustained wind above 25 mph or gusts above 30 mph are No-Go. Use the worst applicable result, and require the site-specific crane manual and qualified lift planner to confirm actual limits.
- Temperature thresholds: for concrete pours, use 40°F as the cold-weather threshold and 50°F as the normal-work threshold. Temperatures at or above 50°F are Go, temperatures from 40°F through below 50°F are Caution, and any required work hour below 40°F is No-Go. These are planning thresholds for the app; actual cold-weather concreting procedures must follow the project specifications and applicable guidance.
- Roofing threshold: rain probability at or below 20% is Go, above 20% through 50% is Caution, and above 50% is No-Go. If precipitation probability is unavailable, use forecast precipitation amount: 0 inches is Go, more than 0 through 0.10 inches is Caution, and more than 0.10 inches is No-Go.
- Data unavailable behavior: show “Data unavailable” instead of a Go, Caution, or No-Go rating when required weather values for a day or hourly period cannot be retrieved. Do not estimate or infer missing values. Keep the location and date visible, preserve any available hourly data, and clearly mark affected activities and hours. If the entire forecast is unavailable, show an empty-state message with Retry and return the user to the existing location and date. If the API partially responds, show available sections normally and mark only the missing section or value as unavailable.
- Crew working hours: apply activity ratings only from 7:00 AM through 5:00 PM in the selected location's local timezone, including during daylight-saving-time changes. Overnight hours do not affect ratings.
- Editable crew schedule: allow the user to set a start time and end time for each workday instead of using fixed 7:00 AM-5:00 PM hours. Default to 7:00 AM-5:00 PM, and validate that the end time is after the start time. The schedule applies to all selected activities unless activity-specific hours are added later.
- 7-day period: begin with the selected starting date and include that date plus the next six local-calendar days. Keep only days with available hourly forecast data.
- Selected site details: show the exact coordinates, address or nearest named location, state, and elevation when available. The user can confirm the selected point as the jobsite.
- Unit and location persistence: retain the selected location, date, units, working hours, and enabled activities for the current session. Save and restore preferences from a local settings file on later launches when filesystem access is available.
- Activity selection: let the user enable or hide crane, concrete, and roofing planning. By default, show all three activities.

## Calculations
- Hourly data: request hourly temperature at 2 meters, precipitation probability, precipitation amount, sustained wind at 10 meters, and wind gusts from the Open-Meteo API. Convert returned values to °F, mph, and inches before applying thresholds.
- Crew-hour filtering: exclude each hour outside the 7:00 AM through 5:00 PM working window. An hour is included when it falls within that window in the selected location's local timezone.
- Crane lift hourly rating: sustained wind and gusts are evaluated separately. Sustained wind at or below 20 mph and gusts at or below 25 mph are Go. Sustained wind above 20 mph through 25 mph or gusts above 25 mph through 30 mph are Caution. Sustained wind above 25 mph or gusts above 30 mph are No-Go. An hour receives the worst result of the sustained-wind and gust ratings. Wind load is not calculated because crane area, suspended load, boom height, and exposure values are not currently inputs.
- Concrete pour hourly rating: temperature at or above 50°F is Go, temperature from 40°F through below 50°F is Caution, and temperature below 40°F is No-Go. Use forecast temperature as the app's only concrete temperature input; do not infer wind chill or concrete-core temperature.
- Roofing hourly rating: rain probability at or below 20% is Go, above 20% through 50% is Caution, and above 50% is No-Go. If rain probability is missing, use precipitation amount: zero inches is Go, more than zero through 0.10 inches is Caution, and more than 0.10 inches is No-Go. If both values are missing, mark the hour Data unavailable.
- Daily aggregation: within each activity and date, if any work-hour is No-Go, the day is No-Go. Otherwise, if any work-hour is Caution, the day is Caution. Otherwise, if all available work-hours are Go, the day is Go. If one or more required work-hours are missing, mark the day Data unavailable unless at least one hour is No-Go or Caution in the available data, in which case that rating takes precedence.
- Workability percentage: assign Go 100%, Caution 50%, and No-Go 0%. Calculate the daily workability percentage as the average of the percentage values for each available work-hour. If a day is missing any work-hour, still calculate the percentage only from available hours and show a visible Data unavailable indicator because the percentage is incomplete.
- Source and reason: store the source and threshold used for every rating. When a day is selected, show the worst hourly values and the weather reason that caused the final daily rating, for example “Wind gust reached 32 mph” or “Temperature reached 38°F.”
- Unit consistency: perform all ratings and daily calculations using the single base-unit set specified in Inputs. Display converted values only after calculations are complete.
- Hour-by-hour detail: show temperature, precipitation probability and amount, sustained wind, and wind gust for every work hour. Show the hourly Go, Caution, No-Go, or Data unavailable rating for each enabled activity.
- Rain timing: calculate and display the predicted rain start time, rain end time, duration, and precipitation amount for each selected day when data is available.
- Temperature extremes: show the daily high and low, freezing-hour count, and whether a temperature below 32°F occurs during working hours or during the concrete work period.
- Wind duration: show peak sustained wind, peak gust, and the number of consecutive or total work-hours at or above each Caution and No-Go threshold. The worst hourly result controls the daily rating.
- Forecast freshness: display the forecast retrieval time and Open-Meteo forecast update time when provided. Allow manual refresh and show the selected location and date without clearing data during refresh.
- Operational warnings: when supported by available weather data, show lightning, severe-weather, wind-advisory, heat, humidity, and freezing warnings. These warnings do not replace the three activity ratings until thresholds for each warning are separately defined.
- Rating changes: compare the current forecast with the most recent successful forecast for the same location and date. Label ratings that changed and show the previous and current rating.

## Outputs
- A 7-day hourly forecast for that location from the free Open-Meteo API, which needs no key
- A calendar view with a go, caution, or no-go rating for each day and each activity:
    - Crane lifts: sustained wind and gusts compared to a crane wind limit
    - Concrete pours: low temperatures compared to cold-weather concreting limits
    - Roofing: chance of rain
- The reason for each day's rating shown when the user clicks it
- For each selected day, show a compact hourly row or expandable hourly panel beneath or beside the activity summary.
- Show daily high and low temperature, peak sustained wind and gust, rain probability, precipitation amount, and rain timing.
- Label forecast freshness and show a manual Refresh control.
- Show a warning when an activity rating is missing or incomplete because one or more required data fields are unavailable.
- Offer desktop print/PDF and export actions for the selected location, date range, activity ratings, hourly data, and refresh timestamp. Export may save a report file chosen by the user.
- Show a persistent safety reminder that the app is for planning only and that users must verify crane wind limits, concrete procedures, and roofing requirements against manufacturer instructions, project specifications, and qualified personnel.
- Include a legend for Go, Caution, No-Go, and Data unavailable, and explain the workability percentage values.

## Features/Look and feel
- Build the interface as a Python desktop application using Tkinter and ttk widgets. Keep a clean, professional, field-friendly appearance that prioritizes legibility and quick scanning over decorative elements.
- Use a clear desktop-window hierarchy: location and planning controls first, followed by the seven-day overview, then selected-day hourly details. Keep the planning-only safety reminder visible but unobtrusive.
- Show an interactive OpenStreetMap street basemap (not satellite imagery) inside the desktop window, initially show the contiguous US, and allow zooming and panning to state level with visible state boundaries. Restrict the map view and location selection to the contiguous US, clearly mark the selected jobsite, show visible map attribution, and provide a concise location summary beside or below it.
- Present forecast days as scannable cards or equivalent. Make activity ratings prominent and show key weather values and units at a glance.
- Give Go, Caution, No-Go, and Data unavailable distinct colors, labels, and icons. Never rely on color alone to communicate a rating.
- Use readable typography, clear unit labels, and sufficient spacing for use on jobsite screens.
- Optimize the window for desktop use and sensible resizing. Support keyboard navigation, visible focus states, and accessible names and labels for controls, map selection, and forecast ratings.
- Provide consistent visual feedback for loading, refreshing, errors, stale or cached forecasts, and missing or unavailable values.

## Validation
11/25/26 in Middleton, ID 83644: 34-52 degrees Fahrenheit. Almost zero precipitation. Max wind 8mph, gusts 17 mph. Crane lifts: Go. Concrete Pours: No-Go. Roofing: Go.

## Validation Results

The app's calculation and input-validation functions were checked against the specified scenario, threshold boundaries, missing-data behavior, date and schedule rules, unit conversions, and timezone handling.

| Validation case | Expected | Actual | Result |
|---|---|---|---|
| 11/25/26 Middleton, ID: crane lifts | Go | Go | Pass |
| 11/25/26 Middleton, ID: concrete pours | No-Go | No-Go | Pass |
| 11/25/26 Middleton, ID: roofing | Go | Go | Pass |
| Crane thresholds and missing wind (8 checks) | Go at or below 20 mph sustained and 25 mph gust; Caution above those limits through 25/30 mph; No-Go above 25/30 mph; missing required wind unavailable | All 8 classifications matched | Pass |
| Concrete thresholds and missing temperature (5 checks) | Go at or above 50°F; Caution from 40°F to below 50°F; No-Go below 40°F; missing temperature unavailable | All 5 classifications matched | Pass |
| Roofing probability and precipitation fallback (9 checks) | Probability: Go through 20%, Caution above 20% through 50%, No-Go above 50%; fallback amount: 0 in Go, above 0 through 0.10 in Caution, above 0.10 in No-Go; both missing unavailable | All 9 classifications matched | Pass |
| Daily aggregation and workability (5 checks) | No-Go precedes Caution; Caution precedes Go; missing hours make an all-Go day unavailable; percentages average available hours | All 5 results matched, including No-Go at 50% with incomplete data and Caution at 75% with incomplete data | Pass |
| Invalid weather fields (8 checks) | Reject out-of-range temperature/probability, negative precipitation/wind, NaN, and infinity | All 8 values were rejected or accepted at the specified boundary | Pass |
| Date, schedule, and unit inputs (11 checks) | Accept dates from 10 days past through 15 days ahead and valid same-day schedules; reject malformed/out-of-range dates, blank or malformed times, equal/reversed times, and unsupported units | All 11 cases matched | Pass |
| Contiguous-US coordinate bounds (4 checks) | Accept coordinates on 24–50° N and 125–66° W limits; reject points outside them | All 4 cases matched | Pass |
| Metric conversions (3 checks) | 32°F → 0°C; 1 mph → 1.6 km/h; 1 in → 25.40 mm | All 3 displayed conversions matched | Pass |
| Missing work hour and daylight-saving fallback (4 checks) | Preserve a missing work hour as Data unavailable; retain both occurrences of a repeated local hour | All 4 cases matched | Pass |
| **Total** | **60 checks** | **60 passed** | **Pass** |

The Middleton case was evaluated using representative scheduled-hour values spanning 34–52°F, with the 34°F value inside the work window, 8 mph maximum sustained wind, 17 mph maximum gust, and near-zero precipitation. The spec does not provide hourly timing, so the concrete No-Go result assumes the sub-40°F hour occurs during work. Stage 6 mentions a second validation location, but no second location's inputs are specified. No live historical forecast was fetched for this calculation check.

## Input Validation and Failure Behavior
- Starting date: reject empty, malformed, or out-of-range dates. The valid range is the previous 10 local calendar dates through the latest date supported by the Open-Meteo forecast endpoint. Show the allowed range and keep the last valid date. Do not fetch or present historical observations for past dates.
- Location: reject locations outside the United States, coordinates outside latitude 24-50 and longitude -125--66, and selections that do not return usable coordinates. Do not allow text entry that is outside the map selection model unless geocoding also verifies and bounds it to the United States.
- Working hours: reject a blank or malformed start/end time and require the end time to be later than the start time. Restrict the schedule to one full local-calendar day; do not accept overnight ranges. Use the last valid schedule and show an inline error.
- Hourly gap: if the API is missing an hour within working hours, do not interpolate it. Mark that hour and activity as Data unavailable. A day with missing hours may only show a rating if the rule in Calculations explicitly allows available No-Go or Caution hours to take precedence.
- API or network failure: preserve the existing location, date, schedule, and previously successful forecast. Show a retryable error and never label the failed data Go, Caution, or No-Go. Disable refresh-dependent actions until the response succeeds.
- Partial API response: reject or mark fields individually when null, not-a-number, infinite, or outside accepted physical ranges. Negative precipitation, precipitation probability outside 0-100%, wind below 0 mph, or temperature outside -150°F to 150°F are invalid. Preserve valid fields and mark invalid or missing fields Data unavailable.
- Unit conversion failure: never convert, compare, or display calculations until a value is validated and a supported unit is selected. Unsupported units or malformed values return an inline error and preserve the existing selection.
- Threshold boundaries: compare exact decimal values consistently, with Go/Caution/No-Go boundaries inclusive as specified. Do not round weather values before applying thresholds.
- Duplicate or reverse 7-day requests: prevent repeated refresh submissions while loading. Loading for the same location/date/schedule must not create duplicate calendar entries or stale results.
- Stale forecast: require a visible refresh timestamp. If cached data is used after a failed refresh, label it Cached and show its retrieval time; never present it as current.
- Timezone and daylight saving: if timezone lookup fails or the API returns timestamps that cannot be resolved to a local hour, mark the affected hours Data unavailable. Never shift values using the user's device timezone.
- Extreme or contradictory values: if sustained wind exceeds gusts or precipitation differs from probability in a way that cannot be reconciled, treat the affected activity data as invalid and unavailable. Do not silently swap or estimate values.

## Out of Scope
- Historical observed weather, archived observations, and historical actual-versus-forecast comparisons. Past dates within the allowed input range may use forecast data returned by the supported forecast endpoint, but must not be represented as observed conditions.
- Locations outside the United States.
- Real-time weather observations, emergency alerts, push notifications, and automated alerting.
- Safety certification, work authorization, or guarantees that an activity is safe. Ratings are planning guidance and do not replace qualified personnel, site procedures, project specifications, or manufacturer limits.
- Detailed engineering calculations, including crane load-chart calculations, crane wind-load modeling, or equipment-specific lift planning.
- Construction scheduling, crew/resource management, project-management workflows, or integrations with project-management systems.
- Multi-user accounts, team collaboration, administrative dashboards, and multi-project portfolio management.
- Actionable activity ratings or safety alerts for hazards without explicitly defined thresholds and supported data sources, including lightning, severe weather, heat stress, humidity, and advisories.

## Build Stages

### Stage 1: Mock up the desktop window
- Build the static Tkinter/ttk window layout with a large US map, location/details panel, date and working-hours controls, unit/activity controls, seven-day results, and an expandable selected-day/hourly detail area.
- Include a clear legend and a persistent planning-only safety reminder.
- Check: Confirm that the resizable desktop window remains readable, controls are grouped logically, and Go/Caution/No-Go/Data unavailable states remain visually distinct without implying equipment approval.

### Stage 2: Add interactive desktop controls
- Implement map selection within the US bounds, local site details, starting-date validation, editable 7:00 AM-5:00 PM working hours, unit selection, activity toggles, and local-file preference persistence.
- Validate invalid dates, locations, and overnight or reversed working-hour ranges.
- Check: Confirm that invalid entries preserve the last valid selection, show a clear inline error, enforce US-only bounds, and restore saved preferences from the local settings file when available.

### Stage 3: Connect Open-Meteo and forecast states
- Request the required hourly fields for the selected coordinates and local timezone.
- Add loading, successful, partial-data, network-error, retry, cached, and refresh-timestamp states.
- Check: Confirm that the location and date remain visible during requests, retries preserve the selection, missing fields are marked individually, and failed or invalid API values never become ratings.

### Stage 4: Implement activity calculations
- Filter hourly data to working hours and calculate crane, concrete, and roofing hourly ratings.
- Aggregate each enabled activity into a daily rating using No-Go first, Caution second, then Go. Calculate the 100/50/0 workability percentage from available hours.
- Check: Confirm that boundary values match the spec, the worst hourly wind or temperature controls the relevant rating, missing hours are not interpolated, and the UI explains the weather value and threshold that caused each result.

### Stage 5: Complete result detail and operational views
- Display seven-day cards, selected-day weather extremes, rain timing, wind duration, freezing-hour count, hourly detail, forecast freshness, rating-change indicators, and operational warnings.
- Provide print/PDF/share actions and preserve the safety disclaimer.
- Check: Confirm that selecting a day updates all detail panels consistently, hourly and daily ratings agree, exports include location, date range, ratings, data timestamp, and disclaimer, and unavailable data is never displayed as a successful value.

### Stage 6: Perform end-to-end validation
- Test representative forecast values, partial API failures, invalid inputs, daylight-saving-time behavior, and the two provided validation locations.
- Review keyboard navigation, accessible labels, contrast, window resizing, retry behavior, and stale-cache labeling.
- Check: Confirm that no invalid input produces a rating, exact threshold boundaries are applied, refresh preserves state, and the main workflow works by keyboard and at a narrow viewport.


