"""Draft-only generation seam. No network, model credentials or provider writes."""
from dataclasses import dataclass
from typing import Protocol

@dataclass(frozen=True)
class EmailContext:
    event_name: str
    brand_name: str
    description: str
    date: str
    start: str
    end: str
    timezone: str
    location: str
    price: str
    capacity: int

@dataclass(frozen=True)
class EmailCopy:
    subject: str
    body: str

class EmailComposer(Protocol):
    """Future AI adapter must return plain subject/body only, never execute actions."""
    def compose(self, context: EmailContext) -> EmailCopy: ...

class TemplateEmailComposer:
    def compose(self, context: EmailContext) -> EmailCopy:
        subject = "You're invited: " + " ".join(context.event_name.split())
        body = (
            f"Hi there!\n\n"
            f"We'd love to welcome you to {context.event_name} with {context.brand_name}.\n\n"
            f"{context.description}\n\n"
            f"Date: {context.date}\n"
            f"Time: {context.start}–{context.end} ({context.timezone})\n"
            f"Location: {context.location}\n"
            f"Tickets: USD {context.price} per guest\n"
            f"Capacity: {context.capacity} guests\n\n"
            f"Reserve your place through our event listing once registration opens.\n\n"
            f"Warmly,\nThe {context.brand_name} team"
        )
        return EmailCopy(subject=subject, body=body)

def compose_email(context: EmailContext) -> EmailCopy:
    # AI slot: replace this server-owned composer with an approved AI adapter later.
    # The caller never chooses a provider or supplies credentials.
    result = TemplateEmailComposer().compose(context)
    if not result.subject.strip() or len(result.subject) > 250 or "\r" in result.subject or "\n" in result.subject:
        raise ValueError("Email composer returned an invalid subject.")
    if not result.body.strip() or len(result.body) > 30000:
        raise ValueError("Email composer returned an invalid body.")
    return result
