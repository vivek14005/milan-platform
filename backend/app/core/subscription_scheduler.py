
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from app.db.database import SessionLocal
from app.api.vendor_subscriptions import process_subscription_notifications

# Subscription notifications temporarily disabled.
SUBSCRIPTION_NOTIFICATIONS_ENABLED = False

scheduler = BackgroundScheduler(timezone="Asia/Kolkata")

def run_subscription_notification_job():
    if not SUBSCRIPTION_NOTIFICATIONS_ENABLED:
        return

    db = SessionLocal()
    try:
        process_subscription_notifications(db)
    except Exception as error:
        print(f"Subscription notification job failed: {error}")
    finally:
        db.close()

def start_subscription_scheduler():
    if not SUBSCRIPTION_NOTIFICATIONS_ENABLED:
        return

    if scheduler.running:
        return

    scheduler.add_job(
        run_subscription_notification_job,
        trigger=CronTrigger(
            hour=9,
            minute=0,
            timezone="Asia/Kolkata"
        ),
        id="daily_subscription_notifications",
        replace_existing=True
    )
    scheduler.start()

def stop_subscription_scheduler():
    if scheduler.running:
        scheduler.shutdown()
