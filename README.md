#  Slideshow Leve em Flask

Um slideshow de mídia leve e eficiente feito com Flask, ideal para TV boxes com hardware limitado. Suporta imagens e vídeos, com transições suaves, cache forte e streaming por HTTP Range.

---

##  Recursos

- Suporte a mídia **versátil**: imagens (JPG, PNG) e vídeos (MP4/WebM).
- **GIFs animados convertidos** automaticamente para MP4 leve (H.264 baseline) para aproveitar decodificação via hardware.
- **Redimensionamento de imagens** no servidor com cache (`/thumb/1280x720/…`), evitando sobrecarga na RAM.
- **Transmissão eficiente de vídeos**:
  - HTTP Range (`206 Partial Content`)
  - `ETag`, `Last‑Modified`, `Cache‑Control: immutable` para caching agressivo.
- Player que:
  - Espera buffer seguro antes de tocar (`readyState`, `buffered`)
  - Avança só no `ended`, sem cortes
  - Tem backup ajustado pelo tempo restante
- Suporte a **fullscreen** e **wake lock** para tela contínua.

---

##  Estrutura do Projeto

```
/
├── app.py                     # Servidor Flask com rotas /media, /thumb, API de playlist
├── templates/
│   └── index.html             # Template principal com stage e controles
├── static/
│   ├── client.js              # Lógica do player leve
│   └── styles.css             # CSS simples e responsivo
├── media/                     # Pasta para colocar mídia original (imagens/vídeos)
├── media_cache/               # Armazena miniaturas redimensionadas
├── tools/
│   └── normalize_media.py     # Script para converter mídia pesada em formatos leves
├── requirements.txt           # Dependências (Flask, Pillow, etc.)
└── README.md                  # Este arquivo
```

---

##  Instalação e Uso

1. Clone o repositório:
   ```bash
   git clone <URL-do-seu-repositório>
   cd <pasta-do-projeto>
   ```

2. Crie e ative um ambiente virtual:
   ```bash
   python -m venv venv
   venv\Scripts\activate  # Windows
   source venv/bin/activate  # macOS/Linux
   ```

3. Instale dependências:
   ```bash
   pip install -r requirements.txt
   ```

4. **Instale o FFmpeg** e adicione ao PATH do sistema. Verifique com:
   ```powershell
   ffmpeg -version
   ```

5. (Recomendado) Prepare sua mídia para performance:
   ```bash
   python tools/normalize_media.py media
   ```

6. Execute o servidor:
   ```bash
   python app.py
   ```
   Ou, em produção:
   ```bash
   gunicorn --worker-class eventlet -w 1 app:app
   ```

7. Acesse no navegador:
   ```
   http://localhost:5000/
   ```

---

##  Como usar

- Coloque suas imagens e vídeos em `media/`.
- O servidor servirá vídeos com streaming e convertidos (no caso dos GIFs).
- Imagens são redimensionadas sob demanda via `/thumb/1280x720/...`.
- O player exibe cada item e avança naturalmente (imagem por tempo, vídeo inteiro).
- Use **F** para fullscreen ou clique/tap no botão exibido.

---

##  Otimizações Principais

- **Sem GIFs pesados**: conversão automática para vídeos leves (MP4).
- **Imagens já no tamanho da tela**, reduzindo uso de CPU/memória.
- **Cache agressivo**, usando `immutable` e controle de versão via `?v=mtime`.
- **Player robusto**: só toca quando buffer suficiente e avança no `ended`.

---

##  Contribuições

Aceitamos melhorias como:

- Ajustar resolução de miniaturas (ex.: `1024x576`)
- Controlar número de loops dos vídeos
- UI para alternar `fitMode` (contain/cover)
- Debugvisor de buffer/readyState na tela

---

##  Tecnologias utilizadas

- Python 3.x, Flask, Flask-SocketIO
- Pillow (imagens), Watchdog (watcher), FFmpeg (via CLI)
- JavaScript ES Modules no cliente + CSS moderno
- HTTP Range / Cache Headers configurados para máximo desempenho

---

##  Licença

MIT License — fique à vontade para usar e colaborar!
