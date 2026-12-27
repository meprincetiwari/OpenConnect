// Only Telegram delivery endpoints call these helpers. System messages are unchanged.
const HEADER = "*↪ Telegram*";
export function labelTelegramText(text) {
    if (typeof text !== 'string' || !text.trim()) throw new Error('Invalid text');
    return HEADER + '\n' + text;
}
export function labelTelegramMedia(content) {
    // Preserve stickers, voice notes, GIFs and documents byte-for-byte.
    if (!content || content.gifPlayback || (!content.image && !content.video)) return content;
    const original = typeof content.caption === 'string' ? content.caption : '';
    const caption = original ? HEADER + '\n' + original : HEADER;
    // Conservatively retain existing long captions; never truncate customer content.
    if (caption.length > 1024) return content;
    return { ...content, caption };
}
