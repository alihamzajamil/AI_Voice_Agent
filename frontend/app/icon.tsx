import { ImageResponse } from "next/og";

export const size = { width: 32, height: 32 };
export const contentType = "image/png";

export default function Icon() {
  return new ImageResponse(
    <div style={{
      width: "100%",
      height: "100%",
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
      gap: 2,
      background: "#23342a",
      borderRadius: 7,
    }}>
      {[7, 12, 19, 12, 7].map((height, index) => (
        <div key={index} style={{ width: 2, height, background: "#a2e2b9", borderRadius: 2 }} />
      ))}
    </div>,
    size,
  );
}
