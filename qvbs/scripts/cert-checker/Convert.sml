fun reach_array xs =
    let
        fun foldFn ((x, y, z), (acc1, acc2, acc3)) = (x :: acc1, y :: acc2, z :: acc3)
        val (list1, list2, list3) = foldr foldFn ([], [], []) xs
    in
        (Vector.fromList list1, Vector.fromList list2, Vector.fromList list3)
    end

fun reward_array xs =
    let
        fun foldFn ((x, y, z, w), (acc1, acc2, acc3, acc4)) = (x :: acc1, y :: acc2, z :: acc3, w :: acc4)
        val (list1, list2, list3, list4) = foldr foldFn ([], [], [], []) xs
    in
        (Vector.fromList list1, Vector.fromList list2, Vector.fromList list3, Vector.fromList list4)
    end
