# Correção da voz Gemini

O runtime agora resolve `config/api_keys.json` a partir da raiz correta do projeto.
Também aceita `GEMINI_API_KEY` ou `GOOGLE_API_KEY` como variáveis de ambiente.

Exemplo de `config/api_keys.json`:

{
  "gemini_api_key": "COLE_SUA_CHAVE_AQUI",
  "live_model": "gemini-3.1-flash-live-preview"
}

Nunca compartilhe a chave real em prints ou chats. Se ela já foi exposta, revogue e gere outra.
