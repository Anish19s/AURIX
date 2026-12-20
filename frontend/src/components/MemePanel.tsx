interface MemePanelProps {
  imageSrc: string;
  imageAlt?: string;
}

export function MemePanel({ imageSrc, imageAlt = 'No, I use AURIX.' }: MemePanelProps) {
  return (
    <img
      src={imageSrc}
      alt={imageAlt}
      className="block h-auto w-full object-contain"
    />
  );
}