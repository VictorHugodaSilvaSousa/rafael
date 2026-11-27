# Rafael v123 — Central de Conversão de Arquivos

## Novos recursos
- Conversão local de imagens: JPG/JPEG, PNG, WEBP, BMP, TIFF, GIF, ICO.
- TXT/MD/CSV/TSV para PDF quando ReportLab estiver disponível.
- CSV/TSV/XLSX/XLS/ODS ↔ XLSX/CSV/JSON/ODS com pandas/openpyxl/odfpy.
- JSON → CSV para listas de objetos.
- Documentos Office ↔ PDF e alguns formatos Office através de LibreOffice/soffice, carregado apenas quando usado.
- ZIP/RAR/TAR/7Z ↔ formatos de arquivo compactado compatíveis via 7-Zip quando disponível. RAR é leitura/extração; criação automática de RAR é bloqueada.
- Áudio/vídeo entre formatos comuns via FFmpeg quando disponível.

## Regras
- O arquivo original nunca é sobrescrito pelo conversor.
- Os resultados recebem o sufixo `_converted` e ganham um índice quando o nome já existe.
- Backends pesados são detectados sob demanda e não são carregados durante a inicialização.
- Arquivos compactados continuam sujeitos às proteções existentes contra path traversal, links simbólicos e limites de tamanho.

## Exemplos
- “Rafael, converta este Word para PDF.”
- “Converta esta planilha para CSV.”
- “Transforme estas imagens em PDF.”
- “Converta este RAR para ZIP.”
- “Converta este MP4 para MP3.”
