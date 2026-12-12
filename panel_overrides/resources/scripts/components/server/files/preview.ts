const imageExtensions = new Set(['avif', 'bmp', 'gif', 'ico', 'jfif', 'jpeg', 'jpg', 'png', 'svg', 'webp']);
const audioExtensions = new Set(['aac', 'flac', 'm4a', 'mp3', 'oga', 'ogg', 'opus', 'wav']);
const videoExtensions = new Set(['m4v', 'mkv', 'mov', 'mp4', 'ogv', 'webm']);
const pdfExtensions = new Set(['pdf']);

export type PreviewKind = 'image' | 'audio' | 'video' | 'pdf';

export const extensionOf = (name: string): string => {
    const dot = name.lastIndexOf('.');
    return dot > 0 ? name.slice(dot + 1).toLowerCase() : '';
};

export const previewKind = (name: string): PreviewKind | null => {
    const extension = extensionOf(name);
    if (imageExtensions.has(extension)) return 'image';
    if (audioExtensions.has(extension)) return 'audio';
    if (videoExtensions.has(extension)) return 'video';
    if (pdfExtensions.has(extension)) return 'pdf';

    return null;
};

export const isPreviewable = (name: string): boolean => previewKind(name) !== null;
