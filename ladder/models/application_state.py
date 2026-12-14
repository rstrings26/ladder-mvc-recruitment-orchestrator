"""Application life-cycle.

DESIGN PATTERN (Behavioral): STATE
----------------------------------
An application moves Submitted -> Under review -> Shortlisted -> Interview ->
Offered -> Accepted, and can end as Rejected or Withdrawn.  Which moves are
legal, and *who* may make them, depends on the current stage.  Instead of one
giant ``if status == ...`` block, every stage is a class that owns its own
legal transitions.  The context (``ApplicationModel`` / facade) just asks the
current state object to transition and receives the next state object.
"""

EMPLOYER, STUDENT = "employer", "student"


class IllegalTransition(Exception):
    """Raised when the current state does not allow the requested move."""


class ApplicationState:
    name = ""
    label = ""
    tone = "neutral"         # drives the colour of the status chip
    terminal = False
    # target state name -> roles allowed to trigger it
    transitions = {}

    def can_transition(self, target, role):
        return role in self.transitions.get(target, ())

    def transition(self, target, role):
        if not self.can_transition(target, role):
            raise IllegalTransition(
                f"A {role} cannot move an application from '{self.label}' to '{STATES[target].label}'."
            )
        return STATES[target]()

    def actions_for(self, role):
        """[(target_name, button_label)] available to ``role`` right now."""
        out = []
        for target, roles in self.transitions.items():
            if role in roles:
                out.append((target, ACTION_LABELS.get((self.name, target), ACTION_LABELS[target])))
        return out


class Submitted(ApplicationState):
    name, label, tone = "submitted", "Submitted", "info"
    transitions = {"under_review": {EMPLOYER}, "rejected": {EMPLOYER}, "withdrawn": {STUDENT}}


class UnderReview(ApplicationState):
    name, label, tone = "under_review", "Under review", "info"
    transitions = {"shortlisted": {EMPLOYER}, "rejected": {EMPLOYER}, "withdrawn": {STUDENT}}


class Shortlisted(ApplicationState):
    name, label, tone = "shortlisted", "Shortlisted", "good"
    transitions = {"interview": {EMPLOYER}, "rejected": {EMPLOYER}, "withdrawn": {STUDENT}}


class Interview(ApplicationState):
    name, label, tone = "interview", "Interview", "good"
    transitions = {"offered": {EMPLOYER}, "rejected": {EMPLOYER}, "withdrawn": {STUDENT}}


class Offered(ApplicationState):
    name, label, tone = "offered", "Offer made", "highlight"
    transitions = {"accepted": {STUDENT}, "rejected": {EMPLOYER}, "withdrawn": {STUDENT}}


class Accepted(ApplicationState):
    name, label, tone, terminal = "accepted", "Accepted", "good", True


class Rejected(ApplicationState):
    name, label, tone, terminal = "rejected", "Not selected", "bad", True


class Withdrawn(ApplicationState):
    name, label, tone, terminal = "withdrawn", "Withdrawn", "neutral", True


STATES = {s.name: s for s in
          (Submitted, UnderReview, Shortlisted, Interview, Offered, Accepted, Rejected, Withdrawn)}

# the forward "route" shown in the UI
ROUTE = ["submitted", "under_review", "shortlisted", "interview", "offered", "accepted"]

ACTION_LABELS = {
    "under_review": "Start review",
    "shortlisted": "Shortlist",
    "interview": "Invite to interview",
    "offered": "Make offer",
    "accepted": "Accept offer",
    "rejected": "Reject",
    "withdrawn": "Withdraw application",
    ("offered", "rejected"): "Rescind offer",
    ("offered", "withdrawn"): "Decline offer",
}


def state_for(name):
    """Build the state object for a stored status string."""
    return STATES[name]()
