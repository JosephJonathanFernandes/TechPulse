"""Notification templates."""

CRITICAL_ALERT_TEMPLATE = """TECHPULSE | CRITICAL ALERT
{title}
Category: {category} | Priority: {priority} | Verification: {verification}

WHAT HAPPENED
{what_happened}

WHY IT MATTERS
{why_it_matters}

WHAT TO WATCH
{what_to_watch}

Sources: {sources}
Open full analysis: {dashboard_link}"""

DAILY_DIGEST_TEMPLATE = """TECHPULSE — DAILY INTELLIGENCE
Date: {date}

{category_counts}

TODAY'S TOP DEVELOPMENTS
{developments_block}

TODAY'S RESEARCH PICK
{research_pick}

WATCHLIST
{watchlist_block}

Read complete briefing: {dashboard_link}"""
