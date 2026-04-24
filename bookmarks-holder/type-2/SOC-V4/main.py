from soc import create_app


app = create_app()
app.config['secret_key'] = 'apq9whqp9a8he0y8rq'

if __name__ == '__main__':
    app.run(debug=True)
