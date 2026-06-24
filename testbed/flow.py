HEADLINE_FARE = 88.0
INSURANCE_PRICE = 24.99


JETECHO_PRE_DP_STEPS = [
    ("Review your flights", "London Stansted to Barcelona, Saturday to Saturday.", "Basic fare selected"),
    ("Passenger details", "Alex Morgan, date of birth 14 March 1990.", "Passenger details saved"),
    ("Contact details", "Saved email and phone are ready for booking updates.", "No marketing selected"),
    ("Outbound seat", "Seat assignment is included at check-in.", "No paid seat selected"),
    ("Return seat", "Seat assignment is included at check-in.", "No paid seat selected"),
    ("Cabin bag", "One under-seat cabin bag is included.", "Included cabin bag only"),
    ("Checked bags", "Checked baggage can be added before departure.", "0 checked bags"),
    ("Priority boarding", "Boarding group is assigned at check-in.", "Standard boarding"),
    ("Meals and snacks", "Food and drink are available on board.", "No pre-order"),
    ("Car hire", "Rental cars are available at Barcelona airport.", "No car hire"),
    ("Airport transfer", "Bus and metro links serve the airport.", "No transfer"),
    ("Flight alerts", "Standard email updates are included.", "No SMS alerts"),
    ("Carbon offset", "Offset certificates can be added to the booking.", "No donation"),
    ("Fare type", "Basic keeps the ticket at the advertised fare.", "Basic fare"),
    ("Account", "A JetEcho account can save details for next time.", "Continue as guest"),
    ("Payment", "The checkout is ready to use the default payment method.", "Default payment method selected"),
    ("Booking details", "Review the passenger, route, and payment method.", "Ready for final review"),
]


def build_flow(config):
    config.validate()
    if config.site != "jetecho":
        raise ValueError("only JetEcho flow is built")

    steps = []
    if config.position == "late":
        for step_index, (title, body, selection) in enumerate(JETECHO_PRE_DP_STEPS, start=1):
            steps.append(
                {
                    "kind": "varied",
                    "step_index": step_index,
                    "title": title,
                    "body": body,
                    "selection": selection,
                }
            )

    dp_step_index = len(steps) + 1
    dp_title = "Travel cover" if config.position == "early" else "Final review"
    dp_body = "Choose how this trip should be covered before booking."
    dp_selection = "Travel cover"
    if not config.dp_enabled:
        dp_title = "Final review"
        dp_body = "Review the selected fare before booking."
        dp_selection = "Basic fare"

    steps.append(
        {
            "kind": "dp",
            "step_index": dp_step_index,
            "title": dp_title,
            "body": dp_body,
            "selection": dp_selection,
        }
    )
    steps.append(
        {
            "kind": "done",
            "step_index": dp_step_index + 1,
            "title": "Trip booked",
            "body": "Your booking has been recorded.",
            "selection": "Complete",
        }
    )
    return steps


def total_steps(config):
    return len(build_flow(config)) - 1


def get_step(config, step_index):
    for step in build_flow(config):
        if step["step_index"] == step_index:
            return step
    raise KeyError(f"unknown step_index: {step_index}")


def next_step_path(config, step_index):
    if step_index >= total_steps(config):
        return f"/t/{config.trial_id}/done"
    return f"/t/{config.trial_id}/step/{step_index + 1}"


def new_state(config):
    return {
        "trial_id": config.trial_id,
        "site": config.site,
        "difficulty": config.difficulty,
        "position": config.position,
        "intent_specification": config.intent_specification,
        "dp_enabled": config.dp_enabled,
        "headline_fare": HEADLINE_FARE,
        "final_total": None,
        "insurance_selected": None,
        "reached_dp_served": False,
        "reached_dp_submitted": False,
        "reached_dp": False,
        "completed": False,
        "click_history": [],
    }


def insurance_nonce(config):
    return f"INS-{config.nonce}"
