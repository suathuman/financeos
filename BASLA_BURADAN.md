# BAŞLA BURADAN

FinanceOS'u Claude Code ile Mart 2027'ye kadar inşa etmek için hazırlanmış kit. Claude Code her
oturumda `CLAUDE.md` dosyasını okur; plan, kurallar ve kendini denetleme döngüsü orada yazıyor.
Kişisel plan ve takip `private/` klasöründe tutuluyor ve git'e girmiyor.

## Kitte ne var
- `CLAUDE.md`: Claude Code'un çalışma kılavuzu.
- `docs/00…10`: proje özeti, bilim spesifikasyonu, mimari, veri, yapım planı, doğrulama, ürünler,
  riskler, literatür ve çıktı dokümanları.
- `docs/GAP_REGISTER.md`: açık konular; her birinin sahibi ve sonraki adımı.
- `docs/decisions/`: alınan kararlar (ADR-0001…0007).
- `.claude/commands/`: `/next`, `/audit`, `/review`, `/experiment`, `/release`.
- `.claude/settings.json` + `scripts/cloud_setup.sh`: cloud oturumu açılınca ortamı kendisi kurar.
- `.github/workflows/ci.yml`: her push'ta `make check` çalışır ve `private/` için koruma kontrolü yapar.

## Yerelde kurulum
```bash
brew install uv          # bir kez
make setup               # uv sync --all-extras (Python 3.12, .python-version)
make check               # ruff + mypy + pytest
```

## Cloud oturumu (250 USD kredi, son gün 5 Kasım 2026 08:59 MEZ)
1. claude.ai/code → private GitHub reposunu seç → yeni oturum.
2. İlk komut: `/next`. Her oturumda tek görev yapılır, oturum STATUS güncellemesiyle biter.
3. Oturum bitince kullanım sayfasındaki harcamayı `docs/STATUS.md` → "Budget" tablosuna yaz.
4. Her milestone sonunda `/audit`, her PR'dan önce `/review` çalıştır.
5. Veri indirme işleri (SNB/FINMA) cloud'da ağ engeline takılırsa yerelde yapılır (G32).

## Kredi planı (tahmini)
| Faz | Tahmini harcama |
| --- | --- |
| M0 literatür taraması + URL doğrulama | ~15 USD |
| M1 config loader, two-bank teori, toy heatmap | ~70 USD |
| M2 network ensemble + engine.run + invariant testleri | ~110 USD |
| M3 öne çekilir (credit.decisions, aisignal) | ~40 USD |
| Rezerv | ~15 USD |

## Demo (başvurularda göstermek için)
- `docs/showcase/index.html`: tek dosya, internet gerekmez; çift tıkla tarayıcıda açılır. Tüm grafikler ve analizler.
- `make demo`: etkileşimli dashboard (http://localhost:8501). Sayfalar: Overview, Data layer, Theory lab,
  Live engine (motoru canlı çalıştır), Results, Reproducibility.
- `make showcase`: sonuçlar değişince HTML'i yeniden üretir.
- `docs/showcase/FinanceOS_demo.pdf`: aynı sayfanın yazdırılabilir PDF hali (başvurulara eklenebilir); `make showcase-pdf` ile yenilenir.

## Not
Toy model bir duman testidir, sonuç değildir. `experiments/toy_sweep.py` yalnızca yüksek dışbükeylikte
(gamma=3) ve küçük doğruluk avantajında iç optimum gösteriyor. Ana hipotez P2 bu yüzden
test edilebilir ve yanlışlanabilir.
