import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { labelTelegramText, labelTelegramMedia } from './telegram_label.js';
const header = "*↪ Telegram*";
test('text prefix preserves original content', () => {
    const text = 'Hi 👋\nsecond line';
    assert.equal(labelTelegramText(text), header + '\n' + text);
    assert.equal(labelTelegramText('x'.repeat(3000)).slice(header.length + 1), 'x'.repeat(3000));
    assert.throws(() => labelTelegramText(' '));
});
test('image and video captions preserve bytes and text', () => {
    for (const key of ['image', 'video']) {
        const data = Buffer.from([1,2,3]);
        const original = { [key]: data, caption: 'hello', seconds: 4 };
        const output = labelTelegramMedia(original);
        assert.equal(output[key], data);
        assert.equal(output.caption, header + '\nhello');
        assert.equal(output.seconds, 4);
        assert.equal(original.caption, 'hello');
        assert.equal(labelTelegramMedia({ [key]: data }).caption, header);
    }
});
test('native attachments and structured payloads remain unchanged', () => {
    for (const content of [{sticker: Buffer.from('x')}, {audio: Buffer.from('x'), ptt: true},
        {video: Buffer.from('x'), gifPlayback: true}, {document: Buffer.from('x')},
        {poll: {name: 'question'}}, {location: {degreesLatitude: 1}}]) {
        assert.equal(labelTelegramMedia(content), content);
    }
});
test('long captions are never truncated', () => {
    const content = {image: Buffer.from('x'), caption: 'x'.repeat(1024)};
    assert.equal(labelTelegramMedia(content), content);
});
test('labels are applied only at the two Telegram endpoints', () => {
    const source = readFileSync(new URL('./production.js', import.meta.url), 'utf8');
    const textRoute = source.slice(source.indexOf("app.post('/send',"), source.indexOf("app.post('/send-media',"));
    const mediaRoute = source.slice(source.indexOf("app.post('/send-media',"), source.indexOf("app.post('/send-structured',"));
    assert.match(textRoute, /labelTelegramText\(text\)/);
    assert.match(mediaRoute, /labelTelegramMedia\(buildMediaContent\(req.body\)\)/);
    assert.equal((source.match(/labelTelegramText\(/g) || []).length, 1);
    assert.equal((source.match(/labelTelegramMedia\(/g) || []).length, 1);
});
