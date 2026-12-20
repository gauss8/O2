//! A rectangle a frame clears, and its clipping to the render area, so no rectangle outside it reaches
//! `vkCmdClearAttachments`. Design: `docs/design/editor.md`.

/// A rectangle in physical pixels, from the top-left corner of the image, +y down. It may lie partly or wholly
/// outside the image: [`ClearPass::rect`](crate::ClearPass::rect) clips it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Rect {
    /// The left edge.
    pub x: i32,
    /// The top edge.
    pub y: i32,
    /// The width.
    pub width: u32,
    /// The height.
    pub height: u32,
}

/// The pixels of `rect` that lie within a render area of `width` by `height` from the origin; `None` where none
/// do. Worked in i64, so no edge overflows; a rectangle whose clipped edges an i32 cannot hold is `None` too, so
/// an offset plus an extent never overflows i32.
pub(crate) fn clip(rect: Rect, width: u32, height: u32) -> Option<Rect> {
    let left = i64::from(rect.x).max(0);
    let top = i64::from(rect.y).max(0);
    let right = (i64::from(rect.x) + i64::from(rect.width)).min(i64::from(width));
    let bottom = (i64::from(rect.y) + i64::from(rect.height)).min(i64::from(height));
    if right <= left || bottom <= top {
        return None;
    }
    i32::try_from(right).ok()?;
    i32::try_from(bottom).ok()?;
    Some(Rect {
        x: i32::try_from(left).ok()?,
        y: i32::try_from(top).ok()?,
        width: u32::try_from(right - left).ok()?,
        height: u32::try_from(bottom - top).ok()?,
    })
}

#[cfg(test)]
mod tests {
    use super::{Rect, clip};

    fn rect(x: i32, y: i32, width: u32, height: u32) -> Rect {
        Rect {
            x,
            y,
            width,
            height,
        }
    }

    #[test]
    fn a_rectangle_inside_the_area_is_kept_whole() {
        assert_eq!(
            clip(rect(10, 20, 30, 40), 100, 100),
            Some(rect(10, 20, 30, 40))
        );
        assert_eq!(
            clip(rect(0, 0, 100, 50), 100, 50),
            Some(rect(0, 0, 100, 50))
        );
    }

    #[test]
    fn a_negative_offset_is_clamped_to_zero_and_the_width_shrinks_with_it() {
        assert_eq!(clip(rect(-5, 0, 10, 10), 100, 100), Some(rect(0, 0, 5, 10)));
        assert_eq!(clip(rect(0, -7, 10, 10), 100, 100), Some(rect(0, 0, 10, 3)));
    }

    #[test]
    fn an_edge_past_the_area_is_cut() {
        assert_eq!(
            clip(rect(90, 95, 20, 20), 100, 100),
            Some(rect(90, 95, 10, 5))
        );
        assert_eq!(
            clip(rect(-10, -10, 200, 200), 100, 80),
            Some(rect(0, 0, 100, 80))
        );
    }

    #[test]
    fn a_rectangle_with_no_pixel_left_is_skipped() {
        assert_eq!(clip(rect(10, 10, 0, 5), 100, 100), None);
        assert_eq!(clip(rect(10, 10, 5, 0), 100, 100), None);
        assert_eq!(clip(rect(100, 10, 5, 5), 100, 100), None);
        assert_eq!(clip(rect(10, 100, 5, 5), 100, 100), None);
        assert_eq!(clip(rect(-5, 10, 5, 5), 100, 100), None);
        assert_eq!(clip(rect(10, -5, 5, 5), 100, 100), None);
        assert_eq!(clip(rect(10, 10, 5, 5), 0, 0), None);
    }

    #[test]
    fn edges_at_the_ends_of_their_types_neither_overflow_nor_leave_the_area() {
        assert_eq!(clip(rect(i32::MAX, 0, u32::MAX, 10), 100, 100), None);
        assert_eq!(
            clip(rect(i32::MIN, i32::MIN, u32::MAX, u32::MAX), 100, 100),
            Some(rect(0, 0, 100, 100))
        );
        assert_eq!(
            clip(rect(50, 50, u32::MAX, u32::MAX), u32::MAX, u32::MAX),
            None
        );
        assert_eq!(clip(rect(i32::MIN, 0, 10, 10), 100, 100), None);
    }
}
