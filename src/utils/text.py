def normalize_button_text(text: str | None) -> str:
    """Оставляет от текста кнопки только буквы и цифры в верхнем регистре."""
    return "".join(
        ch
        for ch in (text or "").upper()
        if ("А" <= ch <= "Я") or ("A" <= ch <= "Z") or ch.isdigit() or ch == "Ё"
    )
