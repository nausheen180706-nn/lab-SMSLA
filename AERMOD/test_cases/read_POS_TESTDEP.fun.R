

#function to read AERMOD fortran post (.PST) file for deposition test cases
print("read_POS_TESTDEP.fun.R")
read_POS_TESTDEP.fun <- function(infile){
   post_data <- read.table(file=infile,skip=8,col.names=c("Xcoord","Ycoord","avgconc","drydep","wetdep","Zelev",
                                                          "Zhill","Zflag","avgtime","group","date","netID"),fill=TRUE)
   return(post_data)
}