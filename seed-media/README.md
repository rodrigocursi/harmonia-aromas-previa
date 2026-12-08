# Fotos do catálogo de demonstração

Fotos da prévia convertidas para `.jpg`, porque a API de imagens da VTEX só aceita `.jpg`, `.png` ou `.gif` por URL pública.

São usadas pela carga de homologação em `harmonia-aromas-faststore/vtex-seed`, com:

```
HARMONIA_SEED_IMAGE_BASE_URL=https://raw.githubusercontent.com/rodrigocursi/harmonia-aromas-previa/claude/sweet-meitner-opr19w/seed-media
```

Para gerar de novo: `node vtex-seed/scripts/build-dataset.mjs <prévia>/index.html --media-out <pasta>`.
