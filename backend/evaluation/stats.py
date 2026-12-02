"""Değerlendirme istatistikleri. Tanımsız durumlar hata vermez: değer None, `note` nedenini söyler.

Kappa ve güven aralığı (Fleiss, Cohen ve Everitt, 1969): basit ve ağırlıklı kappa
için aynı genel formül kullanılır. Uyum ağırlıkları w_ij (basitte birim matris,
doğrusalda 1 - |i-j| / (k-1)), satır ve sütun oranları r_i, c_j, gözlenen uyum
po = Σ w_ij p_ij, beklenen uyum pe = Σ w_ij r_i c_j, kappa = (po - pe) / (1 - pe).
Varyans = [Σ p_ij (w_ij - (w̄_i + w̄_j)(1 - κ))² - (κ - pe(1 - κ))²] / [n (1 - pe)²];
burada w̄_i = Σ_j c_j w_ij ve w̄_j = Σ_i r_i w_ij. Aralık κ ± z·SE, [-1, 1] içine
kırpılır. Bu büyük örneklem yaklaşımıdır; az soruda aralık güvenilir olmayabilir.

Eşleştirilmiş oran farkı için Newcombe (1998) 10. yöntem: iki oranın Wilson
aralıkları, çiftler arası phi korelasyonuyla birleştirilir. Wald aralığından farkı,
oran 0 ya da 1'e yakınken ve uyumsuz çift azken de makul sınır vermesidir.
"""

import math

import numpy as np
from scipy.stats import binomtest, norm, rankdata

from evaluation.common import DEFAULT_ALPHA


def z_value(alpha: float = DEFAULT_ALPHA) -> float:
    return float(norm.ppf(1 - alpha / 2))


def kappa(a: list, b: list, categories: list, weighted: bool = False, alpha: float = DEFAULT_ALPHA) -> dict:
    """İki değerlendiricinin etiketlerinden kappa ve aralık.

    `categories` sıralıdır ve kullanılmayanlar dahil bütün kategorileri içerir:
    doğrusal ağırlıklar kategori sırasına göre hesaplanır.

    Tanımsız durumlar:
    - Hiç veri yoksa kappa None.
    - İki değerlendirici de aynı tek kategoriyi kullandıysa beklenen uyum 1 olur,
      kappa 0/0'dır: None döner. Oransal uyum (`agreement`) yine 1 olarak verilir.
    Birden çok kategoride tam uyum varsa kappa 1 ve SE 0'dır; aralık [1; 1] olur.
    """
    n = len(a)
    if n != len(b):
        raise ValueError("Etiket listeleri aynı uzunlukta olmalı.")
    result = {"n": n, "kappa": None, "se": None, "ci_low": None, "ci_high": None, "agreement": None, "note": None}
    if n == 0:
        result["note"] = "veri yok"
        return result
    k = len(categories)
    index = {c: i for i, c in enumerate(categories)}
    counts = np.zeros((k, k))
    for x, y in zip(a, b):
        counts[index[x], index[y]] += 1
    p = counts / n
    row, col = p.sum(axis=1), p.sum(axis=0)
    w = np.eye(k)
    if weighted:
        steps = np.arange(k)
        w = 1 - np.abs(steps[:, None] - steps) / (k - 1)
    result["agreement"] = float(np.trace(p))
    po = float((w * p).sum())
    pe = float((w * np.outer(row, col)).sum())
    if abs(1 - pe) < 1e-12:
        result["note"] = "tanımsız: iki değerlendirici de tek kategori kullandı (beklenen uyum 1)"
        return result
    value = (po - pe) / (1 - pe)
    w_row = w @ col  # w̄_i
    w_col = row @ w  # w̄_j
    term = (p * (w - (w_row[:, None] + w_col[None, :]) * (1 - value)) ** 2).sum()
    variance = (term - (value - pe * (1 - value)) ** 2) / (n * (1 - pe) ** 2)
    se = math.sqrt(max(float(variance), 0.0))
    if se < 1e-12:
        se = 0.0
        result["note"] = "standart hata 0; aralık bilgi vermez"
    margin = z_value(alpha) * se
    result.update(kappa=float(value), se=se, ci_low=max(-1.0, value - margin), ci_high=min(1.0, value + margin))
    return result


def wilson(successes: int, n: int, alpha: float = DEFAULT_ALPHA) -> dict:
    """Oran ve Wilson aralığı; n = 0 ise oran ve aralık None."""
    if n == 0:
        return {"k": 0, "n": 0, "rate": None, "ci_low": None, "ci_high": None}
    z = z_value(alpha)
    rate = successes / n
    denominator = 1 + z**2 / n
    center = (rate + z**2 / (2 * n)) / denominator
    half = z * math.sqrt(rate * (1 - rate) / n + z**2 / (4 * n**2)) / denominator
    return {"k": successes, "n": n, "rate": rate, "ci_low": max(0.0, center - half), "ci_high": min(1.0, center + half)}


def mcnemar_exact(first_only: int, second_only: int) -> dict:
    """Kesin McNemar: uyumsuz çiftlerde iki yönlü binom testi (p = 0,5).

    Hiç uyumsuz çift yoksa iki koşul arasında fark gözlenmemiştir: p = 1.
    """
    discordant = first_only + second_only
    if discordant == 0:
        return {"first_only": 0, "second_only": 0, "discordant": 0, "p_value": 1.0, "note": "uyumsuz çift yok; p = 1"}
    p_value = binomtest(min(first_only, second_only), discordant, 0.5, alternative="two-sided").pvalue
    return {"first_only": first_only, "second_only": second_only, "discordant": discordant,
            "p_value": float(p_value), "note": None}


def paired_difference(both: int, first_only: int, second_only: int, neither: int, alpha: float = DEFAULT_ALPHA) -> dict:
    """Eşleştirilmiş iki oranın farkı (birinci - ikinci) ve Newcombe 10. yöntem aralığı.

    Phi'nin paydası 0 ise (ör. bir koşulda oran 0 ya da 1) phi 0 alınır (Newcombe, 1998).
    """
    n = both + first_only + second_only + neither
    if n == 0:
        return {"n": 0, "difference": None, "ci_low": None, "ci_high": None}
    first = wilson(both + first_only, n, alpha)
    second = wilson(both + second_only, n, alpha)
    p1, l1, u1 = first["rate"], first["ci_low"], first["ci_high"]
    p2, l2, u2 = second["rate"], second["ci_low"], second["ci_high"]
    denominator = (both + first_only) * (second_only + neither) * (both + second_only) * (first_only + neither)
    phi = (both * neither - first_only * second_only) / math.sqrt(denominator) if denominator else 0.0
    difference = p1 - p2
    low = difference - math.sqrt(max((p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2, 0.0))
    high = difference + math.sqrt(max((p2 - l2) ** 2 - 2 * phi * (p2 - l2) * (u1 - p1) + (u1 - p1) ** 2, 0.0))
    return {"n": n, "difference": difference, "ci_low": max(-1.0, low), "ci_high": min(1.0, high)}


def wilcoxon_signed_rank(differences: list[float]) -> dict:
    """Wilcoxon işaretli sıra testi ve etki büyüklüğü r = Z / √N.

    Sıfır farklar testten çıkarılır (Wilcoxon'un özgün yöntemi); N sıfır olmayan
    farkların sayısıdır ve sıfır fark sayısı ayrıca döner. Puanlar 1-5 olduğu için
    bağlar çoktur, kesin dağılım geçerli olmaz: bağ düzeltmeli normal yaklaşım,
    süreklilik düzeltmesiz kullanılır. Az çiftte p yaklaşıktır.
    Z ve r'nin işareti farkların yönünü gösterir (pozitif: birinci koşul yüksek).
    Bütün farklar sıfırsa test uygulanamaz: değerler None.
    """
    values = np.asarray(differences, float)
    nonzero = values[values != 0]
    n = len(nonzero)
    result = {"pairs": len(values), "zero_differences": len(values) - n, "n": n, "w_plus": None, "w_minus": None,
              "z": None, "p_value": None, "r": None, "note": None}
    if n == 0:
        result["note"] = "veri yok" if len(values) == 0 else "bütün farklar sıfır; test uygulanamadı"
        return result
    ranks = rankdata(np.abs(nonzero))
    w_plus = float(ranks[nonzero > 0].sum())
    w_minus = float(ranks[nonzero < 0].sum())
    _, tie_counts = np.unique(ranks, return_counts=True)
    variance = n * (n + 1) * (2 * n + 1) / 24 - float((tie_counts**3 - tie_counts).sum()) / 48
    z = (w_plus - n * (n + 1) / 4) / math.sqrt(variance)
    result.update(w_plus=w_plus, w_minus=w_minus, z=z, p_value=float(2 * norm.sf(abs(z))), r=z / math.sqrt(n))
    return result


def sample_kappas(a: list, b: list, categories: list, weighted: bool, picks) -> list[float]:
    """Her satırı bir örneklemin çift sırası olan `picks` (tekrar × n) için kappa değerleri.

    `kappa` ile aynı formül; hesaplanamayan örneklem (beklenen uyum 1) NaN olur.
    """
    picks = np.asarray(picks, dtype=int)
    if picks.size == 0:
        return []
    replicates, n = picks.shape
    k = len(categories)
    index = {c: i for i, c in enumerate(categories)}
    first = np.array([index[x] for x in a])[picks]
    second = np.array([index[y] for y in b])[picks]
    counts = np.zeros((replicates, k, k))
    np.add.at(counts, (np.arange(replicates)[:, None], first, second), 1)
    p = counts / n
    row, col = p.sum(axis=2), p.sum(axis=1)
    w = np.eye(k)
    if weighted:
        steps = np.arange(k)
        w = 1 - np.abs(steps[:, None] - steps) / (k - 1)
    po = (w * p).sum(axis=(1, 2))
    pe = np.einsum("ij,ri,rj->r", w, row, col)
    undefined = np.abs(1 - pe) < 1e-12
    values = np.where(undefined, np.nan, (po - pe) / np.where(undefined, 1.0, 1 - pe))
    return values.tolist()


def bootstrap_kappa(a: list, b: list, categories: list, weighted: bool, replicates: int, rng,
                    alpha: float = DEFAULT_ALPHA, max_skipped_share: float = 0.05) -> dict:
    """Kappa için yüzdelik (percentile) bootstrap güven aralığı.

    Etiket çiftlerinden (a[i], b[i]) aynı sayıda çift yerine koyarak çekilir ve `kappa`
    yeniden hesaplanır; bu `replicates` kez yapılır. Aralık, hesaplanabilen kappaların
    alfa/2 ve 1 - alfa/2 yüzdelikleridir (numpy.quantile, doğrusal ara değer).

    `rng` bir random.Random nesnesidir: çağıran tek bir üreteci sabit sırayla kullanırsa
    aynı girdi her zaman aynı aralığı verir.

    Kappanın hesaplanamadığı örneklemler (`kappa` None döndürür; ör. iki taraf da aynı tek
    kategoriye düştüğünde beklenen uyum 1 olur) sayılır ve atlanır. Atlananlar
    `replicates`'in `max_skipped_share` oranından fazlaysa aralık verilmez (None).

    Her örneklemin kappası `kappa` ile aynı formülle (po, pe, aynı ağırlıklar, aynı
    "beklenen uyum 1" sınırı) bütün tekrarlar için birlikte hesaplanır; varyans
    hesaplanmadığı için `kappa`'yı 2000 kez çağırmaktan çok daha hızlıdır.
    """
    n = len(a)
    if n != len(b):
        raise ValueError("Etiket listeleri aynı uzunlukta olmalı.")
    result = {"replicates": replicates, "computed": 0, "skipped": 0, "ci_low": None, "ci_high": None, "note": None}
    if n == 0:
        result["note"] = "veri yok"
        return result
    # Çekim: tekrar başına n kez rng.randrange(n), tekrarlar sırayla
    picks = np.array([[rng.randrange(n) for _ in range(n)] for _ in range(replicates)], dtype=int).reshape(replicates, n)
    values = np.asarray(sample_kappas(a, b, categories, weighted, picks), float)
    defined = ~np.isnan(values)
    result["skipped"] = int((~defined).sum())
    values = values[defined]
    result["computed"] = len(values)
    if not len(values) or result["skipped"] > max_skipped_share * replicates:
        result["note"] = f"hesaplanamadı ({result['skipped']} atlanan örneklem)"
        return result
    low, high = np.quantile(values, [alpha / 2, 1 - alpha / 2])
    result.update(ci_low=float(low), ci_high=float(high))
    return result


# --- Gwet AC1 (2026-12-02, danışman önerisi; kappanın yanında ek ölçü) ----------------------------


def gwet_ac1(a: list, b: list, categories: list) -> float | None:
    """İki değerlendiricinin ağırlıksız Gwet AC1 katsayısı (Gwet, 2008).

    pa = gözlenen uyum (aynı kategori oranı)
    π_k = (A'nın k oranı + B'nin k oranı) / 2
    pe = Σ π_k (1 - π_k) / (q - 1); q = len(categories), yani ölçütün olası kategori sayısı
         (yalnızca gözlenen kategoriler değil)
    AC1 = (pa - pe) / (1 - pe)

    Kategoriler dengesiz dağıldığında (ör. hemen hep "hayır") kappanın beklenen uyumu
    yükselir ve kappa ham uyuma göre çok düşük çıkabilir; AC1'in beklenen uyumu bu durumda
    küçük kalır. pe en çok 1/q olduğundan (q >= 2) payda sıfır olmaz.
    n = 0 ya da q < 2 ise None.
    """
    n = len(a)
    if n != len(b):
        raise ValueError("Etiket listeleri aynı uzunlukta olmalı.")
    q = len(categories)
    if n == 0 or q < 2:
        return None
    pa = sum(x == y for x, y in zip(a, b)) / n
    pe = sum(((a.count(c) + b.count(c)) / (2 * n)) * (1 - (a.count(c) + b.count(c)) / (2 * n)) for c in categories) / (q - 1)
    return (pa - pe) / (1 - pe)


def sample_ac1s(a: list, b: list, categories: list, picks) -> list[float]:
    """Her satırı bir örneklemin çift sırası olan `picks` (tekrar × n) için AC1 değerleri (gwet_ac1 ile aynı formül)."""
    picks = np.asarray(picks, dtype=int)
    if picks.size == 0:
        return []
    replicates, n = picks.shape
    q = len(categories)
    index = {c: i for i, c in enumerate(categories)}
    first = np.array([index[x] for x in a])[picks]
    second = np.array([index[y] for y in b])[picks]
    pa = (first == second).mean(axis=1)
    counts = np.zeros((replicates, q))
    rows = np.arange(replicates)[:, None]
    np.add.at(counts, (rows, first), 1)
    np.add.at(counts, (rows, second), 1)
    pi = counts / (2 * n)
    pe = (pi * (1 - pi)).sum(axis=1) / (q - 1)
    return ((pa - pe) / (1 - pe)).tolist()


def bootstrap_ac1(a: list, b: list, categories: list, replicates: int, rng, alpha: float = DEFAULT_ALPHA) -> dict:
    """AC1 için yüzdelik bootstrap güven aralığı; çekim bootstrap_kappa ile aynı.

    Etiket çiftleri yerine koyarak çekilir (tekrar başına n kez rng.randrange(n), tekrarlar
    sırayla); aralık alfa/2 ve 1 - alfa/2 yüzdelikleridir. AC1 q >= 2 iken her örneklemde
    tanımlıdır, atlanan örneklem olmaz. n = 0 ya da q < 2 ise aralık None.
    """
    n = len(a)
    if n != len(b):
        raise ValueError("Etiket listeleri aynı uzunlukta olmalı.")
    result = {"replicates": replicates, "ci_low": None, "ci_high": None, "note": None}
    if n == 0 or len(categories) < 2:
        result["note"] = "veri yok" if n == 0 else "kategori sayısı 2'den az"
        return result
    picks = np.array([[rng.randrange(n) for _ in range(n)] for _ in range(replicates)], dtype=int).reshape(replicates, n)
    low, high = np.quantile(np.asarray(sample_ac1s(a, b, categories, picks), float), [alpha / 2, 1 - alpha / 2])
    result.update(ci_low=float(low), ci_high=float(high))
    return result
