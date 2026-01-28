import io
import re
import pandas as pd
import streamlit as st


st.set_page_config(page_title="Filtro CSV per ordini", layout="centered")

st.title("Filtro CSV per numeri d’ordine")
st.write("Carica un CSV, inserisci i numeri d’ordine, e scarica il CSV filtrato.")

# -------- Helpers --------
def parse_order_ids(text: str) -> set[str]:
    parts = re.split(r"[\s,;]+", (text or "").strip())
    return {p.strip() for p in parts if p.strip()}

def try_read_csv(uploaded_file) -> tuple[pd.DataFrame, str]:
    """
    Prova diverse combinazioni comuni:
    - sep: ; , \t |
    - encoding: utf-8, utf-8-sig, latin1
    Ritorna df + una stringa con info su come è stato letto.
    """
    raw = uploaded_file.getvalue()

    seps = [";", ",", "\t", "|"]
    encodings = ["utf-8", "utf-8-sig", "latin1"]

    last_err = None
    for enc in encodings:
        for sep in seps:
            try:
                df = pd.read_csv(io.BytesIO(raw), sep=sep, encoding=enc, dtype=str)
                # Consideriamo "valido" se ha almeno 2 colonne o comunque un header sensato
                if df.shape[1] >= 1:
                    info = f"Letto con sep='{sep}' e encoding='{enc}'"
                    return df, info
            except Exception as e:
                last_err = e

    raise RuntimeError(f"Impossibile leggere il CSV con i tentativi standard. Ultimo errore: {last_err}")

def dataframe_to_csv_bytes(df: pd.DataFrame, sep: str = ";") -> bytes:
    # Manteniamo formato europeo con ';' (modificabile)
    return df.to_csv(index=False, sep=sep).encode("utf-8")


# -------- UI --------
uploaded = st.file_uploader("Carica il CSV", type=["csv"])

if uploaded:
    try:
        df, read_info = try_read_csv(uploaded)
        st.success(read_info)
    except Exception as e:
        st.error(str(e))
        st.stop()

    st.subheader("Anteprima file")
    st.dataframe(df.head(20), use_container_width=True)

    st.subheader("Impostazioni filtro")

    col_options = list(df.columns)
    # preselezione intelligente
    preferred = None
    for cand in ["ID Spedizione", "Order", "Order ID", "OrderID", "Numero Ordine", "Riferimento"]:
        if cand in col_options:
            preferred = cand
            break

    selected_col = st.selectbox(
        "Seleziona la colonna che contiene l’ID ordine",
        options=col_options,
        index=col_options.index(preferred) if preferred else 0,
    )

    orders_text = st.text_area(
        "Incolla i numeri d’ordine (uno per riga o separati da spazi/virgole/;)",
        height=140,
        placeholder="260126-DFD345\n260126-5E4206\n260126-F66E49\n260127-B53118",
    )

    order_ids = parse_order_ids(orders_text)

    col1, col2 = st.columns(2)
    with col1:
        exact_match = st.checkbox("Match esatto", value=True)
    with col2:
        case_sensitive = st.checkbox("Case-sensitive", value=True)

    output_sep = st.selectbox("Separatore CSV in output", options=[";", ",", "\t", "|"], index=0)

    if st.button("Filtra"):
        if not order_ids:
            st.warning("Inserisci almeno un numero d’ordine.")
            st.stop()

        series = df[selected_col].fillna("").astype(str)

        # normalizzazione se non case-sensitive
        if not case_sensitive:
            series_cmp = series.str.lower()
            order_ids_cmp = {x.lower() for x in order_ids}
        else:
            series_cmp = series
            order_ids_cmp = order_ids

        if exact_match:
            mask = series_cmp.isin(order_ids_cmp)
        else:
            # match "contiene": una riga passa se contiene uno degli ID inseriti
            # (attenzione: può essere più lento su file grandi)
            pattern = "|".join(re.escape(x) for x in sorted(order_ids_cmp, key=len, reverse=True))
            mask = series_cmp.str.contains(pattern, na=False)

        filtered = df[mask].copy()

        found = set(series_cmp[mask].unique().tolist())
        missing = sorted(order_ids_cmp - found)

        st.subheader("Risultato")
        st.write(f"Righe totali: {len(df)} — Righe mantenute: {len(filtered)}")
        st.dataframe(filtered.head(50), use_container_width=True)

        if missing:
            st.warning("Ordini non trovati nel CSV:")
            st.code("\n".join(missing))

        out_bytes = dataframe_to_csv_bytes(filtered, sep=output_sep)
        st.download_button(
            "Scarica CSV filtrato",
            data=out_bytes,
            file_name="ordini_filtrati.csv",
            mime="text/csv",
        )
else:
    st.info("Carica un CSV per iniziare.")
