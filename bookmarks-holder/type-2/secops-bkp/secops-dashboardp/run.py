# run.py
import ssl
from app import create_app

app = create_app()

if __name__ == '__main__':
    # Create SSL context for HTTPS
    #context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)

    #context.load_cert_chain("/opt/ssl-certs/fullchain.crt","/opt/ssl-certs/scipher.secops.com.key")

    #context.load_verify_locations(cafile="/opt/ssl-certs/chain.crt")

    # Run Flask app on port 443
    #app.run(host='0.0.0.0', port=443, ssl_context=context)
    print("Starting Flask app on port 5001 without SSL for testing...")
    app.run(host='0.0.0.0', port=5001)