	program cutmet
!	JAT this program extracts dates from the full Cordero met files based on dates in dates.aer
	integer(kind=4) :: iyear,imonth,iday,ihour,eof,nhours,i,jday,iflag
	integer(kind=8) :: idate1
	integer(kind=8), allocatable,dimension(:) :: idates
	integer(kind=4) :: inpunit=11,dateunit=12,sfcin=13,pflin=14,sfcout=15,pflout=16
	character(len=10) ::  infile='cutmet.inp'
	character(len=20) :: datefile,sfcfile1,pflfile1,sfcfile2,pflfile2
	character(len=10) :: adate
	character(len=172) :: sfcline
	character(len=300) :: headerline
	character(len=67) :: pflline
	logical :: lfound
	
!	read the cutmet.inp file to get filenames
	open(unit=inpunit,file=infile,status='old')
	read(inpunit,'(a,4(/a))')datefile,sfcfile1,sfcfile2,pflfile1,pflfile2
	close(inpunit)
	
!	read the dates file to get dates and fill arrays
	nhours=0
	eof=0
	open(unit=dateunit,file=datefile,status='old')
	do while (eof == 0)
		read(dateunit,*,iostat=eof)iyear,imonth,iday,ihour
		if (eof == 0) nhours=nhours+1
	enddo
	rewind(dateunit)
	allocate(idates(nhours))
	idates=0
!	calculate idates and assign to array
	i=0
	eof=0
	do while (eof == 0)
		read(dateunit,*,iostat=eof)iyear,imonth,iday,ihour
		if (eof == 0) then
			i=i+1
			write(adate,'(i4,3(i2.2))')iyear,imonth,iday,ihour
			read(adate,'(i10)')idates(i)
		endif
	enddo
	close(dateunit)
!	read the original surface file and write to new file for dates matching idates
	open(unit=sfcin,file=sfcfile1,status='old')
	open(unit=sfcout,file=sfcfile2,status='replace')
	eof=0
	read(sfcin,'(a300)')headerline
	write(sfcout,'(a300)')headerline
	do while (eof == 0)
		read(sfcin,'(a172)',iostat=eof)sfcline
		if (eof == 0) then
			read(sfcline(1:17),*,iostat=iflag)iyear,imonth,iday,jday,ihour
			if (iflag == 0) then
				write(adate,'(i4,3(i2.2))')iyear,imonth,iday,ihour
				read(adate,'(i10)')idate1
				i=1
				lfound=.false.
!				JAT check to see if date matches idates
				do while (i <= nhours .and. .not. lfound)
					if (idate1 == idates(i)) then
						write(sfcout,'(a172)')sfcline
						lfound=.true.
					endif
					i=i+1
				enddo
			endif
		endif
	enddo
	close(sfcin)
	close(sfcout)
	
!	read the original surface file and write to new file for dates matching idates
	open(unit=pflin,file=pflfile1,status='old')
	open(unit=pflout,file=pflfile2,status='replace')
	eof=0
	do while (eof == 0)
		read(pflin,'(a67)',iostat=eof)pflline
		if (eof == 0) then
			read(pflline(1:13),*,iostat=iflag)iyear,imonth,iday,ihour
			if (iflag == 0) then
				write(adate,'(i4,3(i2.2))')iyear,imonth,iday,ihour
				read(adate,'(i10)')idate1
				i=1
				lfound=.false.
!				JAT check to see if date matches idates
				do while (i <= nhours .and. .not. lfound)
					if (idate1 == idates(i)) then
						write(pflout,'(a67)')pflline
						lfound=.true.
					endif
					i=i+1
				enddo
			endif
		endif
	enddo
	close(pflin)
	close(pflout)
	if (allocated(idates)) deallocate(idates)
	end
	