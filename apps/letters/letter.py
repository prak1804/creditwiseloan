"""Decision letter content. The letter states the human decision only: it never includes the
model score or recommendation, which are internal decision support."""
from django.utils import timezone

from .pdf import Page

NAVY, MUTED, GREEN, RED = (0.04, 0.09, 0.18), (0.42, 0.46, 0.53), (0.05, 0.55, 0.38), (0.78, 0.18, 0.22)


def _money(value):
    return f"Rs. {value:,.0f}"


def decision_letter(app) -> bytes:
    review = app.latest_review
    if review is None or app.status not in ("APPROVED", "REJECTED"):
        raise ValueError("A decision letter needs a final human decision.")
    approved = app.status == "APPROVED"
    decided_at = timezone.localtime(review.created_at)
    p, left, width = Page(), 56, 483

    p.rect(0, 0, 595.28, 96, NAVY)
    p.text(left, 50, "CreditWise", 22, "bold", (1, 1, 1))
    p.text(left, 70, "Loan decision support", 10, color=(0.7, 0.77, 0.88))
    p.text(400, 50, "Decision letter", 12, "bold", (1, 1, 1))
    p.text(400, 70, decided_at.strftime("%d %B %Y"), 10, color=(0.7, 0.77, 0.88))

    y = 140
    p.text(left, y, app.applicant_name, 12, "bold")
    if app.applicant_email:
        p.text(left, y + 16, app.applicant_email, 10, color=MUTED)
    p.text(400, y, "Reference", 9, color=MUTED)
    p.text(400, y + 16, app.reference, 12, "bold")

    y = 200
    p.rect(left, y, width, 54, (0.92, 0.97, 0.94) if approved else (0.99, 0.93, 0.93))
    p.rect(left, y, 5, 54, GREEN if approved else RED)
    p.text(left + 22, y + 22, "Application approved" if approved else "Application not approved", 16, "bold", GREEN if approved else RED)
    p.text(left + 22, y + 40, f"Decision recorded by a loan officer on {decided_at:%d %b %Y at %H:%M}", 9.5, color=MUTED)

    y = 290
    p.text(left, y, f"Dear {app.applicant_name},", 11)
    if approved:
        body = (f"Thank you for applying to CreditWise. A loan officer has reviewed your application for a "
                f"{app.loan_purpose.lower()} loan and approved it, subject to verification of your documents. "
                "We will contact you about the next steps before any funds are released.")
    else:
        body = (f"Thank you for applying to CreditWise. A loan officer has carefully reviewed your application for a "
                f"{app.loan_purpose.lower()} loan and is unable to approve it at this time. You are welcome to apply "
                "again if your circumstances change, for example your income, existing loans or savings.")
    y = p.paragraph(left, y + 24, body, width, 10.5)

    y += 18
    p.text(left, y, "Application summary", 11, "bold")
    y += 10
    rows = [("Loan amount", _money(app.loan_amount)), ("Term", f"{app.loan_term} months"), ("Purpose", app.loan_purpose),
            ("Submitted", timezone.localtime(app.submitted_at).strftime("%d %b %Y")), ("Decision", "Approved" if approved else "Not approved")]
    for label, value in rows:
        y += 22
        p.line(left, y - 15, left + width, y - 15)
        p.text(left, y, label, 10, color=MUTED)
        p.text(left + 180, y, value, 10, "bold")
    p.line(left, y + 7, left + width, y + 7)

    y += 40
    p.text(left, y, "How this decision was made", 11, "bold")
    y = p.paragraph(left, y + 20, (
        "Your application was reviewed by a loan officer, who made this decision. A statistical model trained on past "
        "approval decisions was used as decision support; it does not make decisions and does not assess repayment risk. "
        "Gender and marital status were not used by the model."), width, 9.5, color=MUTED)

    p.line(left, 770, left + width, 770)
    p.paragraph(left, 788, ("CreditWise is a portfolio prototype built for demonstration. This letter is not an offer of credit "
                            "and is not issued by a real lender."), width, 8.5, color=MUTED)
    return p.render(title=f"CreditWise decision letter {app.reference}")
