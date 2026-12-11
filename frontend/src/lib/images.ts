/** Room photos are bundled by room category and shown in the supplied order. */
export interface RoomPhoto {
  src: string;
  caption: string;
}

const GALLERIES: Record<string, RoomPhoto[]> = {
  standard: [
    { src: "/images/standard-1.jpg", caption: "Спальня" },
    { src: "/images/standard-2.jpg", caption: "Ванная" },
    { src: "/images/standard-3.jpg", caption: "Вид с балкона" },
  ],
  family: [
    { src: "/images/family-1.jpg", caption: "Спальня" },
    { src: "/images/family-2.jpg", caption: "Ванная" },
    { src: "/images/family-3.jpg", caption: "Балкон" },
  ],
  deluxe: [
    { src: "/images/deluxe-1.jpg", caption: "Спальня" },
    { src: "/images/deluxe-2.jpg", caption: "Ванная" },
    { src: "/images/deluxe-3.jpg", caption: "Терраса" },
  ],
};

const FALLBACK: RoomPhoto[] = GALLERIES.standard;

function galleryFor(roomCategory: string): RoomPhoto[] {
  const category = roomCategory.toLowerCase();
  if (category.includes("family")) return GALLERIES.family;
  if (category.includes("deluxe")) return GALLERIES.deluxe;
  if (category.includes("standard")) return GALLERIES.standard;
  return FALLBACK;
}

export function roomGallery(roomCategory: string): RoomPhoto[] {
  return galleryFor(roomCategory);
}

export function roomCover(roomCategory: string): RoomPhoto {
  return galleryFor(roomCategory)[0];
}
