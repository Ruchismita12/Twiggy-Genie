from fastapi.testclient import TestClient
from backend import commerce, main


def test_chat_history_survives_login_and_is_private(tmp_path, monkeypatch):
    monkeypatch.setattr(commerce, 'PG', False)
    monkeypatch.setattr(commerce, 'DB', 'sqlite:///' + str(tmp_path / 'chat.db'))

    async def reply(token, message, base_url, emit):
        return {'message':'Saved reply', 'kind':'message',
                'trace':[{'tool':'view_cart','args':{'confirmation_id':'private'}}]}

    monkeypatch.setattr(main, 'run', reply)
    with TestClient(main.app) as client:
        def sign(path, name):
            result=client.post('/api/'+path, json={'email':name+'@example.invalid',
                               'password':'test-only-password','profile':{}})
            if path=='signup':
                assert result.json()=={'registered':True}
                return sign('login',name)
            return {'Authorization':'Bearer '+result.json()['token']}

        def history(headers):
            return client.get('/api/chat/history',headers=headers).json()['messages']

        first=sign('signup','first')
        assert client.get('/api/chat/history').status_code==401
        with client.stream('POST','/api/chat',headers=first,json={'message':'My request'}) as response:
            assert 'Saved reply' in response.read().decode()
        expected=[{'role':'user','text':'My request','tools':[]},
                  {'role':'genie','text':'Saved reply','tools':['view_cart']}]
        assert history(first)==expected
        assert history(sign('signup','other'))==[]
        renewed=sign('login','first')
        assert history(renewed)==expected
        assert client.get('/api/chat/history',headers=first).status_code==401
        client.post('/api/chat/new',headers=renewed).raise_for_status()
        assert history(renewed)==[]
