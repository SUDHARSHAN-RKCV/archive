def get_abuseipdb_data(ip: str) -> Dict[str, Any]:
    src=ip
    print(src)
    url = 'https://api.abuseipdb.com/api/v2/check'
    querystring={'ipaddress':src,'maxAgeInDays':'365'}
    headers = { "Accept": "application/json", "Key": ABUSEIPDB_API_KEY }
    response =requests.request(method='GET',url=url,headers=headers,params=querystring)
    get_abuseipdb_data.respo=response
    get_abuseipdb_data.confidence = str( response.json()["data"]["abuseConfidenceScore"])+"%"
    get_abuseipdb_data.country =str(response.json()["data"]["countryName"])
    get_abuseipdb_data.usedby =str(response.json()["data"]["usageType"])
    get_abuseipdb_data.domain =str(response.json()["data"]["domain"])
    get_abuseipdb_data.isp =str(response.json()["data"]["isp"])
    get_abuseipdb_data.repcount =str(response.json()["data"]["totalReports"])
    lastrepdate =str(response.json()["data"]["lastReported"])
    if lastrepdate =="none":
        get_abuseipdb_data.lastrep=None
    else:
        get_abuseipdb_data.lastrep=lastrepdate
    return(get_abuseipdb_data.respo,get_abuseipdb_data.confidence,get_abuseipdb_data.country,get_abuseipdb_data.isp,get_abuseipdb_data.repcount,get_abuseipdb_data.lastrep)

#"abuse_confidence": "NA",
#        "last_reported": "NA",
#        "city": "NA",
#        "country": "NA",
#        "domain": "NA"

def qget_abuseipdb_data(ip: str) -> Dict[str, Any]:
    headers = {
        "Accept": "application/json",
        "Key": ABUSEIPDB_API_KEY
    }
    params = {
        "ipAddress": ip,
        "maxAgeInDays": 90,
        "verbose": True
    }
    try:
        response = requests.get("https://api.abuseipdb.com/api/v2/check", headers=headers, params=params, timeout=5)
        if response.status_code == 200:
            data = response.json()["data"]
            return {
                "abuse_confidence": data.get("abuseConfidenceScore", "NA"),
                "last_reported": data.get("lastReportedAt", "NA"),
                "city": data.get("city", "NA"),
                "country": data.get("countryCode", "NA"),
                "domain": data.get("domain", "NA")
            }
    except Exception as e:
        print(f"AbuseIPDB API error for {ip}: {e}")
    return {
        "abuse_confidence": "NA",
        "last_reported": "NA",
        "city": "NA",
        "country": "NA",
        "domain": "NA"
    }
