def overlaps(first, second):
    same_room = first.room == second.room
    begins_before_end = first.start < second.end
    ends_after_begin = second.start < first.end
    return same_room and begins_before_end and ends_after_begin
