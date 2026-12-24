import {
    downloadMediaMessage
} from '@whiskeysockets/baileys';

const MAX_BYTES = 50 * 1024 * 1024;

export function buildMediaContent(payload) {

    const { type, data, caption, mimetype } = payload;

    if (typeof data !== 'string') {
        throw new Error('Missing media data');
    }

    if (data.length > Math.ceil(MAX_BYTES / 3) * 4) {
        throw new Error('Media exceeds size limit');
    }

    const buffer = Buffer.from(data, 'base64');

    if (!buffer.length || buffer.length > MAX_BYTES) {
        throw new Error('Invalid media size');
    }

    switch (type) {

        case 'image':
            return {
                image: buffer,
                caption: caption || ''
            };

        case 'video':
            return {
                video: buffer,
                mimetype: 'video/mp4',
                caption: caption || '',

                ...(payload.width && payload.height
                    ? {
                        width: payload.width,
                        height: payload.height
                    }
                    : {}),

                ...(payload.seconds
                    ? { seconds: payload.seconds }
                    : {}),

                ...(payload.jpeg_thumbnail
                    ? {
                        jpegThumbnail: Buffer.from(
                            payload.jpeg_thumbnail,
                            'base64'
                        )
                    }
                    : {})
            };

        case 'gif':
            return {
                video: buffer,
                mimetype: 'video/mp4',
                gifPlayback: true
            };

        case 'voice':
            return {
                audio: buffer,
                mimetype: 'audio/ogg; codecs=opus',
                ptt: true
            };

        case 'sticker':
            return {
                sticker: buffer
            };

        case 'document':
            return {
                document: buffer,
                mimetype: mimetype || 'application/octet-stream',
                fileName: String(payload.filename || 'attachment')
                    .replace(/[\\/\r\n]/g, '_')
                    .slice(0, 200)
            };

        default:
            throw new Error('Unsupported media type');
    }
}

export async function extractMedia(message) {

    const content = message.message || {};

    const types = {
        imageMessage: 'image',
        videoMessage: 'video',
        audioMessage: 'voice',
        stickerMessage: 'sticker',
        documentMessage: 'document'
    };

    for (const [key, type] of Object.entries(types)) {

        if (!content[key]) continue;

        const item = content[key];

        if (
            item.viewOnce ||
            Number(item.fileLength || 0) > MAX_BYTES
        ) {
            return null;
        }

        const buffer = await downloadMediaMessage(
            message,
            'buffer',
            {}
        );

        if (buffer.length > MAX_BYTES) {
            return null;
        }

        return {
            type: item.gifPlayback ? 'gif' : type,
            data: buffer.toString('base64'),
            mimetype: item.mimetype || '',
            caption: item.caption || '',
            filename: item.fileName || 'attachment'
        };
    }

    return null;
}
