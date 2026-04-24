from datetime import date, timedelta, datetime
import datetime
import calendar
import pendulum


def datemkr():
    # current month date range
    today = datetime.datetime.now()
    lldate = calendar.monthrange(today.year, today.month)[1]
    datemkr.tdate = date(today.year, today.month, today.day)
    startd = date(today.year, today.month, 1)
    endd = date(today.year, today.month, lldate)
    datemkr.month_start = (startd)
    datemkr.month_end = (endd)

    # current week date range
    datemkr.curweek = pendulum.now()
    datemkr.start_w = datemkr.curweek.start_of('week')
    datemkr.end_w = datemkr.curweek.end_of('week')
    datemkr.week_start = (
        date(datemkr.start_w.year, datemkr.start_w.month, datemkr.start_w.day))
    datemkr.week_end = (
        date(datemkr.end_w.year, datemkr.end_w.month, datemkr.end_w.day))

    return(datemkr.tdate, datemkr.month_start, datemkr.month_end, datemkr.week_start, datemkr.week_end)
