' Finish the document in LibreOffice, which fills in the contents, the index and the numbers of the pages.

' Lengths are in hundredths of a millimetre. LibreOffice draws its pages below each other with such a gap.
Const PAGE_HEIGHT = 29700
Const PAGE_GAP = 500
' How far down a page a note may reach, which is a little above the foot, and the space between two notes.
Const LOWEST = 27400
Const APART = 296

' Read a flat ODF document, fill in what counts pages, and save it as an ODT with its fonts. The addresses of both files
' stand in the environment, since a name with an umlaut wouldn't arrive as an argument on every machine.
Sub SaveAsOdt()
	Dim document As Object, turn As Integer, place As Integer, textTop As Long
	Dim hidden(0) As New com.sun.star.beans.PropertyValue
	Dim how(0) As New com.sun.star.beans.PropertyValue
	On Error GoTo Wrong
	hidden(0).Name = "Hidden"
	hidden(0).Value = True
	document = StarDesktop.loadComponentFromURL(Environ("BOOK_ODT_SOURCE"), "_blank", 0, hidden())
	' The contents need room themselves, so the numbers are right only after a second turn.
	For turn = 1 To 3
		For place = 0 To document.DocumentIndexes.Count - 1
			document.DocumentIndexes.getByIndex(place).update()
		Next place
		document.TextFields.refresh()
	Next turn
	textTop = CLng(Environ("BOOK_ODT_TOP"))
	' A note that LibreOffice has stopped at the end of its page stands where it should only after a second turn.
	For turn = 1 To 3
		PartNotes(document, textTop)
	Next turn
	how(0).Name = "FilterName"
	how(0).Value = "writer8"
	document.storeToURL(Environ("BOOK_ODT_TARGET"), how())
	If Not IsNull(document) Then document.close(True)
	Exit Sub
Wrong:
	' A document that stays open would keep the program running for ever.
	Open ConvertFromUrl(Environ("BOOK_ODT_SAID")) For Output As #1
	Print #1, Error() & ", in line " & Erl()
	Close #1
	If Not IsNull(document) Then document.close(True)
End Sub

' Let no note in the margin lie on another one or on the foot of its page. LibreOffice breaks some lines in another place
' than the browser does, so a note can come too close to the one above it. It goes down as far as it has to, and the notes
' at the end of a page go up together.
Sub PartNotes(document As Object, textTop As Long)
	Dim cursor As Object, note As Object, place As Integer, count As Integer, first As Long
	Dim last As Integer
	last = document.TextFrames.Count
	Dim notes(last) As Object
	Dim pages(last) As Integer
	Dim was(last) As Long
	Dim tops(last) As Long
	Dim heights(last) As Long
	cursor = document.CurrentController.getViewCursor()
	For place = 0 To document.TextFrames.Count - 1
		note = document.TextFrames.getByIndex(place)
		If Left(note.Name, 10) = "Marginalia" Then
			cursor.gotoRange(note.getText().getStart(), False)
			notes(count) = note
			pages(count) = cursor.getPage()
			' Heights count from the text of the first page, whose upper margin is 24 mm in every form.
			was(count) = cursor.getPosition().Y + 2400 - (pages(count) - 1) * (PAGE_HEIGHT + PAGE_GAP)
			tops(count) = was(count)
			heights(count) = note.LayoutSize.Height
			If count > 0 Then
				If pages(count - 1) = pages(count) And tops(count) < tops(count - 1) + heights(count - 1) + APART Then
					tops(count) = tops(count - 1) + heights(count - 1) + APART
				End If
			End If
			count = count + 1
		End If
	Next place
	For place = count - 1 To 0 Step -1
		first = LOWEST
		If place < count - 1 Then
			If pages(place + 1) = pages(place) Then first = tops(place + 1) - APART
		End If
		If tops(place) + heights(place) > first Then tops(place) = first - heights(place)
	Next place
	For place = 0 To count - 1
		' More notes than a page has room for stay as they are.
		If tops(place) >= textTop - 100 And Abs(tops(place) - was(place)) > 20 Then
			notes(place).VertOrientPosition = notes(place).VertOrientPosition + was(place) - tops(place)
		End If
	Next place
End Sub
