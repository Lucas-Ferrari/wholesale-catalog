# Loaded automatically by gunicorn from the working directory (/app).
# The access log shows the proxy chain so TRUSTED_PROXY_HOPS can be checked against real
# traffic (research.md §7, T051). Logged IPs are kept only as long as Railway keeps logs.
access_log_format = '%(h)s xff="%({x-forwarded-for}i)s" xrip="%({x-real-ip}i)s" "%(r)s" %(s)s %(M)sms'
